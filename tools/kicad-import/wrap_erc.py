#!/usr/bin/env python3
"""Make a copy of an imported project that kicad-cli can check in one ERC run.

usage: wrap_erc.py SRC_DIR PROJECT_NAME DST_DIR
then:  kicad-cli sch erc --format json -o erc.json DST_DIR/PROJECT_NAME.kicad_sch

KiCad 10's EAGLE importer makes every EAGLE sheet a top-level sheet (top_level_sheets in the
.kicad_pro), and `kicad-cli sch erc` checks only the file it is given, so global labels to other
sheets show up as dangling. This copies the sheets into DST_DIR (page1.kicad_sch ...), adds a root
schematic that holds them as sheet symbols, and rewrites the symbol instance paths
"/<sheet uuid>" -> "/<root uuid>/<sheet uuid>" in the copies. SRC_DIR is only read.
Wire and label violations are reported under the root path "/"; match them by position.
Written for STEP800 r1 (December 2026, KiCad 10.0.4).
"""
import json, os, re, shutil, sys, uuid

src, proj, dst = sys.argv[1:4]
os.makedirs(dst, exist_ok=True)
pro = json.load(open(os.path.join(src, proj + '.kicad_pro')))
tops = pro['schematic']['top_level_sheets']
root_uuid = str(uuid.uuid4())

# sheet 1 file usually shares the project name; rename it in the copy
mapping = {}
for i, t in enumerate(tops, 1):
    newname = f'page{i}.kicad_sch'
    mapping[t['filename']] = newname

for t in tops:
    txt = open(os.path.join(src, t['filename']), encoding='utf-8').read()
    # instance paths "/<top uuid>"  ->  "/<root>/<top uuid>"
    n = txt.count(f'(path "/{t["uuid"]}"')
    txt = txt.replace(f'(path "/{t["uuid"]}"', f'(path "/{root_uuid}/{t["uuid"]}"')
    open(os.path.join(dst, mapping[t['filename']]), 'w', encoding='utf-8').write(txt)
    print(t['filename'], '->', mapping[t['filename']], 'paths rewritten:', n)

for f in os.listdir(src):
    if f.endswith('.kicad_sym') or f in ('sym-lib-table', 'fp-lib-table'):
        shutil.copy(os.path.join(src, f), dst)
del pro['schematic']['top_level_sheets']
pro['sheets'] = [[root_uuid, 'Root']] + [[t['uuid'], t['name']] for t in tops]
json.dump(pro, open(os.path.join(dst, proj + '.kicad_pro'), 'w'), indent=2)

sheets = []
for i, t in enumerate(tops):
    x = 20 + i * 60
    sheets.append(f'''	(sheet
		(at {x} 20)
		(size 40 20)
		(exclude_from_sim no)
		(in_bom yes)
		(on_board yes)
		(dnp no)
		(stroke (width 0.1524) (type solid))
		(fill (color 0 0 0 0.0000))
		(uuid "{t['uuid']}")
		(property "Sheetname" "{t['name']}" (at {x} 19 0) (effects (font (size 1.27 1.27)) (justify left bottom)))
		(property "Sheetfile" "{mapping[t['filename']]}" (at {x} 41 0) (effects (font (size 1.27 1.27)) (justify left top)))
		(instances (project "{proj}" (path "/{root_uuid}" (page "{i + 2}"))))
	)''')
root = f'''(kicad_sch
	(version 20260306)
	(generator "eeschema")
	(generator_version "10.0")
	(uuid "{root_uuid}")
	(paper "A4")
	(lib_symbols)
{chr(10).join(sheets)}
	(sheet_instances (path "/" (page "1")))
	(embedded_fonts no)
)
'''
open(os.path.join(dst, proj + '.kicad_sch'), 'w', encoding='utf-8').write(root)
print('root', root_uuid)
