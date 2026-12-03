<?php
// Read-only DB connection/latency diagnostics. Works on MySQL/MariaDB (status counters) and any driver (latency probe).
// No credentials or parameters are printed. Usage via bin/db-stats.sh [probes=200]
$app = require __DIR__.'/_boot.php';
use Illuminate\Support\Facades\DB;
$probes = (int) ($argv[1] ?? 200); $drv = DB::getDriverName(); $out = ['driver' => $drv];
$t = hrtime(true); DB::purge(); DB::connection()->getPdo(); $out['connectMs'] = round((hrtime(true) - $t) / 1e6, 2);
$lat = [];
for ($i = 0; $i < $probes; $i++) { $t = hrtime(true); DB::select('select 1'); $lat[] = (hrtime(true) - $t) / 1e6; }
sort($lat); $p = fn ($q) => round($lat[(int) min(count($lat) - 1, floor($q * count($lat)))], 3);
$out['selectOneMs'] = ['p50' => $p(.5), 'p95' => $p(.95), 'p99' => $p(.99), 'max' => round(end($lat), 3)];
if (in_array($drv, ['mysql', 'mariadb'])) {
    $st = collect(DB::select("SHOW GLOBAL STATUS WHERE Variable_name IN ('Threads_connected','Threads_running','Max_used_connections','Connections','Aborted_connects','Slow_queries','Innodb_row_lock_waits','Innodb_row_lock_time_avg','Ssl_cipher')"))->pluck('Value', 'Variable_name');
    $out['status'] = $st; $out['maxConnections'] = DB::selectOne("SHOW VARIABLES LIKE 'max_connections'")->Value ?? null;
    $out['connectionUsagePct'] = $out['maxConnections'] ? round(100 * ($st['Threads_connected'] ?? 0) / $out['maxConnections'], 1) : null;
    $out['tls'] = ! empty($st['Ssl_cipher']);
} else { $out['note'] = 'Connection-pool/lock counters NOT MEASURED on '.$drv.' (embedded DB, no network hop).'; }
echo json_encode($out, JSON_PRETTY_PRINT).PHP_EOL;
