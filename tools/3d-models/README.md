# 3d-models

現行機種（STEP400 r1 / STEP800 r1）の基板の 3D モデル用に、部品の 3D モデル（STEP）をスクリプトで作るツール。計画と判断記録は [`docs/findings/3d_models_r1_plan.md`](../../docs/findings/3d_models_r1_plan.md)。

- CadQuery（Python）で作る。`pip install cadquery`（プレビューには `cairosvg` と `pillow` も使う）
- 寸法はデータシートを基準にする（M6）。スクリプトの各寸法に出典を付ける:
  - `[DS]` 図面・表に寸法が書かれている
  - `[MEAS]` 寸法の記入はないが、図面から測った（記入された寸法で縮尺を合わせた）
  - `[FP]` r1 のフットプリント（または Eagle のパッケージ）の位置に合わせた
  - `[EST]` 図面に描かれていない（内部などの見えない部分）ので推定した。外形・取付に関わる寸法には使わない
- 座標は KiCad 標準ライブラリの規約（KLC F9.3）どおり。原点はフットプリントの原点、KiCad 側の offset / rotate は 0（M5）。フットプリントの Y（下向き）はモデルでは反転する
- 色は `cq.Assembly` の色として STEP に入る（KiCad の 3D ビューアで表示される）。色の定義は `parts/common.py`。金属は実物より暗めにする（KiCad はつや消しで照らすので、明るい灰色はほぼ白に見える）
- CadQuery 2.8 は Python 3.11 以上が要る（Python 3.10 で入る 2.3 は、今の OCP と組み合わせると動かない）
- ファイル名は部品の型番（M8）。ライセンスは CC-BY-SA 4.0 ＋ KiCad ライブラリと同じ例外（M7）

## ファイル

| ファイル | 役割 |
|---|---|
| `parts/*.py` | 自作モデル（1 部品 1 ファイル）。`models()` で（ファイル名, アセンブリ）を返す |
| `boards.py` | 基板ごとの対応表: フットプリント → 自作モデル / KiCad 標準モデル（回転・位置の補正つき）/ なし |
| `build_all.py` | 自作モデルをまとめて STEP に出力する |
| `fit_kicad.py` | KiCad 標準のフットプリントを r1 のフットプリントにパッド名で重ね、回転・位置の補正を求めて `boards.py` に書く |
| `check_pins.py` | `boards.py` のすべての割り当てを照合する（モデルを KiCad と同じ変換で置き、各パッドの位置にピン・端子があるか） |
| `install_models.py` | 基板の KiCad プロジェクトに入れる: 自作 STEP を `<board>.3dshapes/` にコピーし、`<board>.pretty` の `(model …)` を書き換える |
| `prepare_board.py` | 基板ファイル（`.kicad_pcb`）を 3D 出力用に整える（KiCad の GUI を使わない）: フットプリントをライブラリにつなぐ、ライブラリの `(attr …)` と `(model …)` を写す、DNP の指定、レールの除去。設定は `boards.py` の `PCB` |
| `kicad_std.py` | KiCad 標準ライブラリを読む共通処理 |
| `fetch_lcsc_datasheet.py` | LCSC からデータシートを取得する |

KiCad 標準のフットプリントと 3D モデルは、インストールされた KiCad 10 のもの（macOS: `/Applications/KiCad/KiCad.app/Contents/SharedSupport/`）を使う。別の場所なら `--kicad-shared` で指定する。

## 使い方

```sh
# データシートを取得（*.lcsc.com への接続が必要）。非公開の work/datasheets/ に置く
python3 fetch_lcsc_datasheet.py C8410 --out ../../work/datasheets

# 自作モデルを出力（--preview で <名前>_views.png も出す: 上・前(-Y)・横(+X)・後(+Y)・斜め）
python3 build_all.py ../../work/3d_models --preview

# KiCad 標準モデルの回転・位置を求めて boards.py に書く（対応表を変えたとき）
python3 fit_kicad.py step400_r1 --kicad-lib ../../../STEP400_git/hardware/step400_r1/step400_r1.pretty --write
python3 fit_kicad.py step800_r1 --kicad-lib ../../../../STEP800/STEP800_git/hardware/step800_r1/step800_r1.pretty --write

# すべての割り当てを照合する（OK / NG / ??）
python3 check_pins.py

# 基板の KiCad プロジェクトに入れる（--apply なしなら変更点の表示だけ）
python3 install_models.py step400_r1 --project ../../../STEP400_git/hardware/step400_r1 --models ../../work/3d_models --apply

# 基板ファイルを整える（オプションなしなら確認だけ。--out で別ファイル、--in-place で上書き。KiCad で開いている間は上書きしない）
python3 prepare_board.py step400_r1 --project ../../../STEP400_git/hardware/step400_r1 --bom ../../../STEP400_git/hardware/step400_r1.0.1_BOM.csv --in-place

# 3D の確認と出力（Mac。kicad-cli は /Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli）
kicad-cli pcb render --side top --quality high -o top.png <基板>.kicad_pcb
kicad-cli pcb export step --no-dnp --subst-models -o <基板>_3d.step <基板>.kicad_pcb
```

`check_pins.py` の結果は 1 フットプリント 1 行で、`OK` / `NG`（パッドの位置に何もない）/ `??`（対応表にないフットプリント）。極性のある 2 端子部品（LED・ダイオード）は形が左右対称なので、照合ではなく `boards.py` のパッド名の対応（シルクのカソード側から決めたもの）で向きが決まる。実在しない端子のパッドなど、照合から外したものは `check_pins.py` の `SKIP` に理由とともに書く。

## 新しい部品を追加する手順

1. BOM の型番から LCSC の品番を調べ、`fetch_lcsc_datasheet.py` でデータシートを取得する
2. `parts/<メーカー>_<型番>.py` を作る。寸法に `[DS]` / `[MEAS]` / `[FP]` / `[EST]` の出典を付け、`models()` で（ファイル名, アセンブリ）を返す。座標はフットプリントの原点に合わせる
3. `python3 build_all.py <出力先> <モジュール名> --preview` で出力し、`<名前>_views.png` を図面と見比べる
4. `boards.py` の基板の表に 1 行足して、`check_pins.py` で照合する
5. この README の部品の表に足す
6. `install_models.py` で基板のプロジェクトに入れる

## 部品

| スクリプト | 部品（ファイル名） | データシート | 使う基板（フットプリント） | 注意 |
|---|---|---|---|---|
| `kangnex_wj15edgvc_381.py` | Kangnex WJ15EDGVC-3.81-4P | LCSC C8410、図面 A（2024-03-10） | 400 / 800 のモーター端子（`691321300004`） | KiCad で確認済み（2026-12-06） |
| `kangnex_wj25c_b_762.py` | Kangnex WJ25C-B-7.62-2P | LCSC C8422 | 400 / 800 の電源端子台（`WJ25C-B-7.62-2P`） | |
| `box_header_254.py` | Ckmtw B-3000S06P-0110（2×3）、BOOMELE 2.54-2*5P（2×5） | LCSC C132438、C5665 | 400 J7（`61200621621`）、800 J2（`61201021621`） | 内部の床の高さは推定 |
| `hanrun_hr871181a.py` | HanRun HR871181A | LCSC C49312、REV.01 | 400 / 800 の Ethernet（`HR871181A`） | 図面が縮尺どおりでなく開口の寸法もないため、開口は一般的な RJ45 ジャックの比率（製品写真で確認） |
| `xkb_dc_005_5a_20.py` | XKB DC-005-5A-2.0 | LCSC C381116、rev A1（2025-04-22） | 400 / 800 の DC ジャック（`POWERJACK_SLOT`） | rev A1 でピン位置が変わった。ピンは r1 のフットプリントに合わせた |
| `xkb_u262_161n_4bvc11.py` | XKB U262-161N-4BVC11 | LCSC C319148、rev A1 | 400 / 800 の USB-C（`USB-C_USB2.0-TYPE-C`） | |
| `xunpu_tf_115k.py` | XUNPU TF-115K | LCSC C266621、rev A | 400 / 800 の microSD（`TF-115K`） | 高さは 1.80〜2.00 の中央値 |
| `kangshen_dsic08lsget.py` | kangshen DSIC08LSGET | LCSC C3293158、KE-DSIC-008-S-A | 400 / 800 の DIP スイッチ（`CTS-219-08`） | |
| `alps_skrpabe010.py` | ALPS SKRPABE010 | LCSC C115360（ALPS カタログ） | 400 / 800 のリセット（`SKRP`） | |
| `cjiang_fnr5040s.py` | cjiang FNR5040S150MT | LCSC C167969（FNR シリーズ） | 400 L1（`L5045_L`） | |
| `st_powerstep01.py` | ST POWERSTEP01（VFQFPN 11×14×1.0） | ST DS9836 Rev 8 表 79 | 400 U1〜U4（`IC_POWERSTEP01_VIA`） | 本体と 1 番ピンの印のみ |
| `rubycon_px_10x16.py` | Rubycon 100PX100MEFC10X16（φ10×16） | LCSC C88775（PX シリーズ） | 400 の電解コンデンサ（`E5-10,5`） | 高さは標準値 16。最大は 17.5（L＋α） |
| `jst_xa_bxxb_xask_1.py` | JST B03B-XASK-1 | LCSC C265055（XA カタログ） | 400 / 800 の 3 ピン（`B3B-XASK-1`） | KiCad 10 に JST XA のモデルがないため自作 |
| `cui_p78e05_1000.py` | CUI P78E05-1000 | CUI P78E-1000（表の外形のみ） | 800 PS1（`CONV_P78E05-1000`） | **要確認**: 図面を読めていない。ピンの長さ・太さ、浮き上がりは推定 |

KiCad 標準の 3D モデルを使うもの（ここでは作らない）: チップ部品・IC、水晶・発振器、1.27 mm 2×5 ヘッダ（20021121-00010C4LF）、SMD 電解コンデンサ（STEP800 の NICHICON_D10）。対応は `boards.py`。

「使う基板」は `boards.py` の表と `check_pins.py` で照合済み（STEP400 r1・STEP800 r1 とも KiCad のフットプリントで、2026-12-06）。KiCad 標準のうち、フットプリント名どおりでないもの:

- STEP800 の L6470H（`HTSSOP28_VIA`）: KiCad 10 の `HTSSOP-28-1EP_…_EP2.85x5.4mm` は 3D モデルのファイルがないため、本体が同じ `…_EP3.4x9.5mm` のモデルを使う
- STEP800 の Q1（`TO252`）: r1 と KiCad でリードとタブのパッドの間隔が違う（7.3 / 6.3 mm）ため、リードだけで重ねる

`fit_kicad.py --write` は、指定した基板の表（`STEP800_R1 = {…}` など）の中だけを書き換える。
