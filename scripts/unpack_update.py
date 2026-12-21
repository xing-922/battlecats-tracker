#!/usr/bin/env python3
"""Actions 用：新包 舊包 版本號 -> 解包 diff，產 version-jp-{ver}.json（diff 原始分類，網站格式需再整理）。"""
import subprocess, sys, json, shutil
new, old, ver = sys.argv[1], sys.argv[2], sys.argv[3]
subprocess.run([sys.executable, 'scripts/bc_tool.py', 'update', new, '--old-pkg', old, '-o', '/tmp/unpack-out'], check=True)
diff = json.load(open('/tmp/unpack-out/diff.json'))
json.dump({'diff': diff}, open(f'version-jp-{ver}.json', 'w'), ensure_ascii=False)
print('written', f'version-jp-{ver}.json')
