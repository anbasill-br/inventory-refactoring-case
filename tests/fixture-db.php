<?php
// Disposable integration fixture only. Never use these credentials in production.
$pdo = new PDO('mysql:host=db;dbname=ims_enterprise_db;charset=utf8mb4', 'root', 'test-only-password', [
    PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
    PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
    PDO::ATTR_EMULATE_PREPARES => false,
]);
