<?php
// Boots Laravel only when the caller declared an isolated environment; refuses anything else.
if (getenv('PERF_ISOLATED') !== '1' && getenv('PERF_ALLOW_REMOTE_DB') !== '1') {
    fwrite(STDERR, "REFUSED: set PERF_ISOLATED=1 with DB_* pointing at an isolated test database (or PERF_ALLOW_REMOTE_DB=1 with explicit user authorization).\n");
    exit(3);
}
$root = getenv('CLAUDE_PROJECT_DIR') ?: getcwd();
require $root.'/vendor/autoload.php';
$app = require $root.'/bootstrap/app.php';
$app->make(Illuminate\Contracts\Console\Kernel::class)->bootstrap();
return $app;
