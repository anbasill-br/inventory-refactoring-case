# AI refactoring case: inventory transfer integrity

## Upstream and baseline

This case uses [zixuanng/Lightweight-Inventory-Management-System](https://github.com/zixuanng/Lightweight-Inventory-Management-System), upstream commit `6162c29a17407af9af0a60756790edc0c608cca5`. The original MIT license and copyright notice are retained. The application is plain PHP with PDO and MariaDB/MySQL; it models products, batches, warehouse locations, per-batch stock, stock transfers, purchase orders and audit logs. Transfers are created as pending and move stock on receipt. The code guards writes with role checks and CSRF tokens.

## Architecture and business flow

`index.php` and the vanilla JavaScript frontend call versioned PHP endpoints under `api/v1/`. `config/db.php` opens the MySQL/MariaDB connection through PDO with prepared statements and exceptions; `config/auth.php` implements session-based role checks, CSRF verification and application audit logging. The repository has no Composer or PHP framework dependency. Its SQL schema uses InnoDB tables, including `products`, `product_batches`, warehouse `locations`, `inventory`, `stock_transfers`, transfer line items, `stock_logs` and `audit_logs`.

The creation endpoint stores a pending transfer and its lines. The receipt endpoint locks the transfer, subtracts stock at the source, credits the destination, writes stock logs and marks the transfer received inside a database transaction. The inventory balance is uniquely keyed by product, batch and location, but product and batch use separate foreign keys; those keys alone do not establish that a batch belongs to the selected product. Transfers do not reserve stock before receipt.

## Reproduced baseline failures

The tests in `tests/transfer_regression.py` were run against the unmodified upstream application with the original seed data, in an isolated Docker environment using PHP 8.3 and MariaDB 11.4. On the baseline, **3 of 4 tests failed**: insufficient stock, absent source inventory, and duplicate transfer lines all returned HTTP 200 instead of rejecting receipt. A valid transfer and replay test passed.

A separate diagnostic request recorded the actual effects:

- Transferring 31 units from a source with 30 returned HTTP 200, set the source balance to **-1**, credited **31** at the destination, and marked the transfer `Received`.
- Transferring 5 units from a product/batch/location with no inventory row returned HTTP 200, left the source at **0**, credited **5** to the destination, and marked the transfer `Received`.

The cause is in `api/v1/transfers/update.php`: the unconditional source `UPDATE` is not checked before the destination credit and stock logs are written. A missing source row changes zero rows but the code continues. The duplicate-line case similarly overdraws a single source balance. See `tests/README.md` for the isolated, destructive-to-fixture-only reproduction procedure.

## Initial AI-proposed fix

The first proposed change made the source decrement conditional on an existing balance with enough stock. It checks the affected-row count and rolls the whole transaction back with HTTP 409 before any destination credit when the condition fails. In MariaDB, the conditional `UPDATE` takes a row lock, so concurrent attempts cannot both debit the same units based on a stale pre-check. The four initial HTTP integration tests then passed, including a two-line transfer that would otherwise overdraw a source balance.

## Independent adversarial review of the first fix

A separate review pass used new HTTP integration tests rather than relying on the original four tests. It found a real gap in the initial AI solution: conditional subtraction assumes the transfer quantity is positive, but the existing creation endpoint accepts zero, negative and mismatched product/batch values. With the initial fix in place, submitting quantity **-5** returned HTTP **201** at creation and HTTP **200** on receipt; the source increased from **30 to 35** and the destination decreased from **0 to -5**. The test for a pre-existing negative transfer line also returned HTTP 200. The creation endpoint accepted a product with a batch belonging to a different product (HTTP 201), and accepted zero (HTTP 201). All four new review tests failed against the first fix.

This is a demonstrated limitation of the first AI-proposed change, not a hypothetical warning: the successful baseline regression suite did not exercise malformed transfer lines or legacy invalid records. The review was performed as a separate adversarial test pass over the proposed patch; it was not an independent human audit.

## Final correction and regression results

The final change validates every requested line before creating a transfer: product ID, batch ID and quantity must be positive whole numbers, and the referenced batch must belong to the product. It also checks persisted transfer lines again during receipt, because old records may already contain invalid quantities or mismatched product/batch pairs. A bad legacy line returns HTTP 409 and rolls back the entire receipt, including any earlier lines in the same transfer. The guarded source update remains in place for missing or insufficient stock. The existing valid-transfer behavior and two stock-log entries are preserved.

The revised test run against PHP 8.3 and MariaDB 11.4 passed **5/5 transfer regression tests** and **5/5 adversarial review tests**. The tests cover missing and insufficient source balances, duplicate lines, an ordinary successful transfer and replay, zero/negative/fractional/boolean/missing quantities, a mismatched product/batch, and rollback when a legacy invalid line follows a valid line. In a real concurrent HTTP test using separate authenticated sessions and four PHP development-server workers, two transfers each attempted to move 20 units from a balance of 30: one returned HTTP 200, the other HTTP 409, and the final balances were 10 at source and 20 at destination.

## Scope and limitations

The checks cover the transfer paths named above, not the entire application. Purchase-order state rules, other endpoints, authentication design, and general production hardening were outside this case. The original destination select-then-insert behavior can still encounter concurrent insert conflicts when different sources credit a previously empty destination; this case does not claim to fix or test that scenario. Existing exception handlers can expose database errors to clients; they were not changed here. The application should not be represented as comprehensively security-audited on the basis of these tests.
