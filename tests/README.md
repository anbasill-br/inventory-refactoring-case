# Disposable integration fixture

These tests intentionally manipulate inventory and must **never** run against a real database. The Compose project below creates an isolated MariaDB database and a PHP/PDO-MySQL server bound only to `127.0.0.1:18323`. The fixed password in this fixture is test-only and must not be used in deployment. The original source tree is mounted read-only, with a fixture database configuration mounted over `config/db.php` inside the test container only.

From the repository root, with Docker Compose and Python 3:

```sh
docker compose -p ims-refactor-qa -f tests/compose.yaml up --build -d
IMS_DISPOSABLE_TEST=1 python3 tests/transfer_regression.py
# On a host requiring sudo for Docker, set IMS_DOCKER='sudo docker'.
docker compose -p ims-refactor-qa -f tests/compose.yaml down -v
```

`down -v` deletes the disposable fixture database; never use it on a project containing data you want to retain. The suite logs in as the upstream demo manager, exercises the actual HTTP endpoints with a session and CSRF token, and checks MariaDB balances and stock logs. It deliberately refuses to run without the explicit environment flag. The database helper invokes container `ims-refactor-qa-db-1` and resets a few balances, so do not reuse that container name for non-test data.

The adversarial follow-up checks use the same fixture:

```sh
IMS_DISPOSABLE_TEST=1 python3 tests/transfer_review.py
```

The fixture enables four PHP development-server workers so that the concurrent-receipt regression uses separate authenticated HTTP sessions against MariaDB. The application binds to loopback on the host; it is not intended as an Internet-facing environment.
