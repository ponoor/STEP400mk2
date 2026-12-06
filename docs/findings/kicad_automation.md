# KiCad 操作の自動化の手段（2026-12-06 調査）

> 正本: このファイル（`docs/findings/kicad_automation.md`）。claude.ai のプロジェクトの `FINDINGS_kicad_automation.md` は写し。

作成: 2026-12-06
目的: STEP400 r1 の 3D モデル作業（[`3d_models_r1_plan.md`](3d_models_r1_plan.md) 5.5 の手順 4）を中心に、KiCad 10 の操作を Claude から自動化する手段を整理する。
関連: [`3d_models_kicad_import_library.md`](3d_models_kicad_import_library.md)（6 章: KiCad 10 は Mac のみ）

> Web の文書・各プロジェクトの README を読んだ結果。MCP サーバ・IPC API は手元ではまだ試していない。

---

## 1. 結論

1. **手順 4 は、MCP がなくてもほぼ自動化できる**。KiCad 本体が要るのは `kicad-cli`（STEP 出力・3D の静止画）だけで、残りは S 式のファイルを直接書き換えれば済む → `tools/3d-models/prepare_board.py`（2026-12-06 作成）。
2. GUI でしかできないのは「ライブラリからフットプリントを更新」。今回の変更は `(model …)` と `(attr …)` だけなので、**ライブラリから基板のフットプリントへスクリプトで写せば、この操作は要らない**。取り込みで動かした文字の位置が戻る心配もない。
3. 本当の制約は「どこで動かすか」。KiCad 10 は Mac にしかなく、`device_bash` は Linux なので Mac の `kicad-cli` を呼べない → **Mac 上の Claude Code（ターミナル）で動かす**のが一番素直。MCP サーバを使う場合も Mac 上で動かすことになる。
4. MCP サーバはいくつもあるが、どれも個人開発で、裏側は公式の IPC API・SWIG（`pcbnew`）・`kicad-cli`・ファイル直接編集の組み合わせ。今回の用途では、自前のスクリプトに足りないものを補う程度。

## 2. KiCad 公式の手段

| 手段 | KiCad 10 での状態 | KiCad 起動 | 今回の用途 |
|---|---|---|---|
| `kicad-cli` | `pcb export step`（`--no-dnp`、`--subst-models`、`--component-filter` など）、`pcb render`（`--side`、`--quality`、`--zoom`、透明背景）、`jobset run`、`fp upgrade`、`pcb upgrade` | 不要 | STEP 出力、3D の確認画像（各方向の PNG を Claude が見る） |
| IPC API（`kicad-python` / `kipy`） | GUI の KiCad が動いている必要がある。9 / 10 では出力機能なし（11 から）。ヘッドレスは 11 から。回路図・ライブラリエディタは未対応。`Footprint.models` あり | 必要（設定 → プラグイン → API サーバを有効化） | 開いている基板のフットプリントの 3D モデル・位置の読み書き。「ライブラリから更新」に当たる命令は見当たらない |
| SWIG（`import pcbnew`） | 10 では残っている（非推奨）。11 で削除、10.99 のナイトリーでは既に削除 | 不要（KiCad 同梱の Python で基板を読み書き） | `FPID` 変更、`Add3DModel`、DNP、外形の削除、保存まで一通りできる。ただし 10 限り |
| ファイル直接編集（S 式） | 常に可能 | 不要 | 今のツール群の方式 |

## 3. MCP サーバ（2026-12 時点）

| 名前 | 方式 | 特徴・注意 |
|---|---|---|
| mixelpixx/KiCAD-MCP-Server（MIT） | SWIG が既定、IPC は実験的 | KiCad 9 / 10。macOS は実験的。`add_footprint_3d_model`、`export_3d`（STEP など）、KiCad 10 のバリアントで DNP、外形の置き換え。「ライブラリから更新」は明示されていない。ツールが 100 前後と多い |
| Konnect-EDA（上の後継、Orchis.ai） | Rust、IPC API ＋ `kicad-cli` | KiCad 10 のプラグイン。クローズドソース。個人は無料だが、**企業は 1.0 以降商用ライセンスが要る**（PONOOR は法人なので要確認） |
| `kicad-mcp`（PyPI） | IPC API | `--editor-type` で回路図 / 基板などを選ぶ。KiCad の起動が前提 |
| `kicad-buddy`（PyPI） | IPC ＋ `kicad-cli` ＋ ファイル直接 | 基板のライブ編集は IPC、出力は CLI、ライブラリはファイル |
| `mcp-server-kicad`（PyPI） | ファイル ＋ `kicad-cli` | 回路図が中心。基板側のツールは 4 つだけ |
| lamaalrajih/kicad-mcp | ファイル解析中心 | プロジェクトの一覧・解析が主 |

## 4. 手順 4 の各作業と手段

| 作業 | 手段 | KiCad 起動 |
|---|---|---|
| ライブラリ ID（`step400_r1:<名前>`）を付ける | `prepare_board.py` | 不要 |
| 3D モデル・種類（SMD / スルーホール）を基板に反映 | `prepare_board.py`（ライブラリの `(model …)` と `(attr …)` を写す） | 不要 |
| DNP の指定 | `prepare_board.py`（`(attr … dnp)`、`--bom` で BOM と照合） | 不要 |
| レールの除去 | `prepare_board.py`（`boards.py` の `PCB` にレールの y の範囲） | 不要 |
| 3D の確認 | `kicad-cli pcb render` で画像 → Claude が確認。最後に人間が 3D ビューアで一度見る | 不要（最終確認のみ GUI） |
| STEP 出力 | `kicad-cli pcb export step --no-dnp` | 不要 |

- 基板ファイルの書き換えは、KiCad で開いていない状態で行う（開いたままだと保存で上書きされる。`prepare_board.py --in-place` はロックファイルがあれば止まる）。`CLAUDE.md` の決まりどおり事前に了承を取る。
- GUI の画面操作（computer use）は最後の手段。ダイアログの多い操作は遅く、誤操作の確認も要る。
- 確認済み（2026-12-06、KiCad 10.0.4）: DNP は `(attr smd dnp)` / `(attr through_hole dnp)` の形で読まれる（ファイル形式の文書は古く、`dnp` の記載がない）。同梱の Python の `pcbnew` で `IsDNP()` が真になり、`SaveBoard` で保存し直しても同じ形で書かれる。`kicad-cli pcb render` と `pcb export step --no-dnp` で DNP の部品が外れることも確認。
- 書き換えた基板の書式は、KiCad 同梱の Python（`/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3`）で `pcbnew.LoadBoard` → `SaveBoard` して元と比べると確かめられる。差が出なければ、KiCad が自分で書く形と同じ。
- `kicad-cli` の「基板の読み取りに失敗しました」は、ファイルがない・途中で切れている・空のときも同じ文言で、行番号は出ない。まずパスと、Dropbox の同期が終わっているかを確かめる。
