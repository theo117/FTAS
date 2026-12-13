#!/usr/bin/env python3
"""Run an isolated Apache preview on Debian/Ubuntu without changing system config."""

import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=4173)
    args = parser.parse_args()
    apache = shutil.which("apache2")
    modules = Path("/usr/lib/apache2/modules")
    if not apache or not (modules / "mod_rewrite.so").is_file():
        parser.error("Install Apache with mod_rewrite, or run browser-insights.mjs against an existing preview")
    if not 1024 <= args.port <= 65535:
        parser.error("Choose a local port between 1024 and 65535")
    with tempfile.TemporaryDirectory(prefix="ftas-insights-apache-") as temporary:
        runtime = Path(temporary)
        # Exercise the actual site configuration except its production-only
        # HTTPS/hostname redirect; localhost uses HTTP on a different port.
        omitted = ("RewriteCond %{HTTPS}", "RewriteCond %{HTTP_HOST}", "RewriteRule ^ https://")
        local_rules = "\n".join(line for line in (ROOT / ".htaccess").read_text().splitlines()
                                if not any(marker in line for marker in omitted))
        (runtime / "site.conf").write_text(local_rules + "\n")
        quoted_root = str(ROOT).replace('"', '\\"')
        configuration = f'''ServerRoot "/etc/apache2"
DefaultRuntimeDir "{runtime}"
PidFile "{runtime}/apache.pid"
Listen 127.0.0.1:{args.port}
ServerName localhost
LoadModule mpm_event_module {modules}/mod_mpm_event.so
LoadModule authz_core_module {modules}/mod_authz_core.so
LoadModule dir_module {modules}/mod_dir.so
LoadModule mime_module {modules}/mod_mime.so
LoadModule rewrite_module {modules}/mod_rewrite.so
LoadModule headers_module {modules}/mod_headers.so
TypesConfig /etc/mime.types
ErrorLog "{runtime}/error.log"
LogLevel warn
DocumentRoot "{quoted_root}"
<Directory "{quoted_root}">
  AllowOverride None
  Require all granted
  Options FollowSymLinks
  Include "{runtime}/site.conf"
</Directory>
'''
        config = runtime / "httpd.conf"
        config.write_text(configuration)
        process = subprocess.Popen([apache, "-f", str(config), "-DFOREGROUND"])
        print(f"Local preview: http://127.0.0.1:{args.port} (Ctrl+C to stop)", flush=True)
        try:
            result = process.wait()
            if result:
                error_log = runtime / "error.log"
                if error_log.exists():
                    print(error_log.read_text())
                raise SystemExit(result)
        except KeyboardInterrupt:
            process.terminate()
            process.wait(timeout=10)


if __name__ == "__main__":
    main()
