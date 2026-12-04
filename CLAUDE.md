# CLAUDE.md — STEP400mk2

## リポジトリ
- `ponoor/STEP400mk2`（**公開**）。STEP400 の次のリビジョン（r2 / mk2）のハードウェア開発。設計中で、未製造。
- Dropbox の `StepperProject/STEP400/STEP400mk2/` にある。claude.ai のプロジェクト「STEP400mk2 Hardware design」とも資料を共有している。**資料の正本はこのリポジトリ**で、プロジェクトの資料は写し。
- 最初に `docs/README.md`（索引）を読む。全体の進め方は `docs/plan.md`、決定と保留は `docs/decisions.md`。
- 現在のタスクは、人間が渡す `work/TASK_*.md` を正とする。指示書がなければ人間に聞く。報告は `work/REPORT_*.md`。
- 指示書で許可されていない commit・push・PR・タグ・マージはしない。`git add` はファイルを指定する。

## 資料の置き場所
| 場所 | 中身 | 公開 |
|---|---|---|
| `docs/` | 設計資料（プラン、要求、判断記録、アーキテクチャ、調査結果、参照元） | 公開 |
| `work/` | 指示書・報告、引き継ぎ（`work/handoff/`）、供給・見積・原価（`work/sourcing/`）、データシートの写し（`work/datasheets/`） | **非公開**（.gitignore、Dropbox で同期） |
| `hardware/` | KiCad プロジェクト（`step400/`）と共通ライブラリ（`lib/`、`step_series`） | 公開 |
| `firmware/`、`tools/`、`mechanical/`、`production/` | 検査用ファームウェア、PC 側ツール、機構、製造データ | 公開 |

- `work/` の内容を `docs/` に写すときは、**供給・取引先・見積・原価・数量など社外秘の内容を除く**。
- 作業中の結果は `work/REPORT_*.md` に書き、結論が出たら `docs/findings/` に移し、判断が要るものは `docs/decisions.md` に候補として足す。決定は人間が行う。

## 言語
- 設計資料・指示書・報告は日本語。対外的な文書（README、datasheets.md、リリースの資料）は英語。
- KiCad のシンボル・フットプリントの名前、コード、コミットメッセージは英語。

## 参照元（読むだけ。書き込まない）
`docs/references.md` に一覧がある。主なもの（このリポジトリからの相対パス）:
- R1: `../STEP400_git/hardware/`（Eagle、PDF、BOM、KiCad 取り込み `step400_r1/`）
- proto_r4: `../STEP400_prototype_git/rev4/hardware/`、`../STEP400_dev/STEP400_proto_r4/`
- Brake Board: `../EM_Brake/`
- ファームウェア: `../../step-series-unified-firmware/`（その CLAUDE.md の決まりは、そのリポジトリで作業するときに従う）
- 読めない場合は `/add-dir` で追加するか、人間に頼む。

Eagle の回路図（XML）からネットの接続を取り出すときは、Python で `part` / `net` / `pinref` を読む（`docs/findings/r1_schematic_phase0.md` の方法）。Eagle では配線が重なっていても pinref がなければ非接続である点に注意（KiCad の取り込みでは接続になることがある。`docs/findings/kicad-import-audit-step400_r1.md`）。

## KiCad
- KiCad 10。共通ライブラリ `step_series`（`hardware/lib/`）を `${KIPRJMOD}/../lib/...` で参照する。
- R1 から持ってくるフットプリントは、データシートと照合してからライブラリに入れる。
- 部品には LCSC 品番をフィールドで持たせる（実装は JLCPCB）。
- KiCad のファイルを直接書き換えるときは、事前に人間の了承を取り、変更後に ERC / DRC の結果を報告する。

## 作業前の確認
- 追跡済みファイルに中身のある未コミットの変更があれば、止まって報告する。
- Dropbox の競合コピーを確認する（`find . -name '*conflict*' -o -name '*競合*'`）。

## 制約
- オンラインのドキュメントやデータシートは読めない前提。手元のもの（`work/datasheets/`、`docs/references.md` のローカルの資料）を使い、足りなければ人間に頼む。
- 部品の定格・ピン配置など、データシートで確かめていないことは「要確認」と書く。推測で回路を決めない。
