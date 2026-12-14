<?php
// In-process request profiler: runs real GET requests through the HTTP kernel as the synthetic admin.
// Usage (via bin/profile.sh): php profile-request.php /products [/orders ...]  → JSON on stdout.
$app = require __DIR__.'/_boot.php';
use Illuminate\Http\Request; use Illuminate\Support\Facades\DB;
$email = getenv('PERF_USER_EMAIL');
if (!$email) { fwrite(STDERR, "Set PERF_USER_EMAIL to a seeded test user in the isolated database.\n"); exit(2); }
$user = \App\Models\User::where('email', $email)->firstOrFail();
$kernel = $app->make(Illuminate\Contracts\Http\Kernel::class);
$norm = fn ($sql) => preg_replace(['/\s+/', '/\b\d+\b/', "/'[^']*'/", '/\(\?(,\s*\?)*\)/'], [' ', 'N', '?', '(?)'], $sql);
$results = []; $q = [];
DB::listen(function ($e) use (&$q) { $q[] = ['sql' => $e->sql, 'ms' => $e->time, 'b' => $e->bindings]; });
foreach (array_slice($argv, 1) as $uri) {
    foreach (['cold', 'warm'] as $phase) {
        $q = [];
        $app['auth']->guard('web')->setUser($user);
        memory_reset_peak_usage();
        $t = hrtime(true); $c = getrusage();
        $res = $kernel->handle(Request::create($uri, 'GET'));
        $ms = (hrtime(true) - $t) / 1e6; $c2 = getrusage();
        $cpu = (($c2['ru_utime.tv_sec'] - $c['ru_utime.tv_sec']) + ($c2['ru_stime.tv_sec'] - $c['ru_stime.tv_sec'])) * 1000
             + (($c2['ru_utime.tv_usec'] - $c['ru_utime.tv_usec']) + ($c2['ru_stime.tv_usec'] - $c['ru_stime.tv_usec'])) / 1000;
        $groups = [];
        foreach ($q as $x) { $k = $norm($x['sql']); $groups[$k]['n'] = ($groups[$k]['n'] ?? 0) + 1; $groups[$k]['ms'] = ($groups[$k]['ms'] ?? 0) + $x['ms']; }
        $dup = 0; $n1 = 0; $slow = [];
        foreach ($groups as $k => $g) {
            if ($g['n'] > 1) $dup += $g['n'] - 1;
            if ($g['n'] >= 5 && stripos($k, 'select') === 0 && str_contains($k, '?')) $n1++;
        }
        arsort($groups); uasort($groups, fn ($a, $b) => $b['ms'] <=> $a['ms']);
        $top = [];
        foreach (array_slice($groups, 0, 3, true) as $k => $g) {
            $plan = null;
            $first = collect($q)->first(fn ($x) => $norm($x['sql']) === $k);
            if ($first && stripos($first['sql'], 'select') === 0) {
                try { $drv = DB::getDriverName();
                    $plan = DB::select(($drv === 'sqlite' ? 'EXPLAIN QUERY PLAN ' : 'EXPLAIN ').$first['sql'], $first['b']);
                    $plan = array_map(fn ($r) => (array) $r, $plan);
                } catch (\Throwable $e) { $plan = 'explain failed'; }
            }
            $top[] = ['shape' => mb_substr($k, 0, 200), 'count' => $g['n'], 'ms' => round($g['ms'], 2), 'plan' => $plan]; // bindings never emitted
        }
        $results[] = ['uri' => $uri, 'phase' => $phase, 'status' => $res->getStatusCode(), 'requestMs' => round($ms, 1), 'cpuMs' => round($cpu, 1),
            'peakMemMb' => round(memory_get_peak_usage(true) / 1048576, 1), 'queries' => count($q), 'dbTotalMs' => round(array_sum(array_column($q, 'ms')), 2),
            'duplicates' => $dup, 'nPlusOne' => $n1, 'respKb' => round(strlen($res->getContent()) / 1024, 1), 'topQueries' => $top];
    }
}
$json = json_encode($results, JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES).PHP_EOL;
$dir = (getenv('CLAUDE_PROJECT_DIR') ?: getcwd()).'/.claude/helmet/perf-out'; // collect.py reads this (agents cannot redirect stdout)
if (is_dir($dir) || @mkdir($dir, 0775, true)) { @file_put_contents($dir.'/profile-'.time().'.json', $json); }
echo $json;
