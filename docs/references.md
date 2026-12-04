# 参照元

設計データはコピーせず、元の場所を参照する。相対パスは、Dropbox の `StepperProject/STEP400/STEP400mk2/` から見たもの。これらのフォルダには書き込まない。

## 設計データ

| 資料 | 相対パス | リポジトリ |
|---|---|---|
| R1 回路図・基板（Eagle）、回路図 PDF、寸法図、BOM（r1.0.0 / r1.0.1） | `../STEP400_git/hardware/` | [ponoor/STEP400](https://github.com/ponoor/STEP400)（公開、develop） |
| R1 の KiCad への取り込み | `../STEP400_git/hardware/step400_r1/` | 同上 |
| proto_r4 回路図・基板（Eagle） | `../STEP400_prototype_git/rev4/hardware/step400_proto_r4.sch`、`.brd` | kanta/STEP400_prototype |
| proto_r4 の BOM・回路図 PDF・Eagle 一式（zip） | `../STEP400_dev/STEP400_proto_r4/` | なし（Dropbox のみ） |
| Brake Board（EMB-STEP400）の Eagle・BOM・PDF | `../EM_Brake/`、`../STEP400_git/hardware/brakeBoard.*` | ponoor/STEP400 |
| STEP800 の設計データ・試作 | `../../STEP800/` | — |

## ソフトウェア・ドキュメント

| 資料 | 相対パス | リポジトリ |
|---|---|---|
| ファームウェア（STEP400 / STEP800 共通） | `../../step-series-unified-firmware/` | [ponoor/step-series-universal-firmware](https://github.com/ponoor/step-series-universal-firmware) |
| HIL テストベンチ | `../../step-series-unified-firmware/tools/hil/` | 同上 |
| ドキュメント、設定ツール（configGenerator） | `../../step-series-support/` | — |
| PowerSTEP01 ライブラリ | `../Ponoor_PowerSTEP01_Library/` | ponoor/Ponoor_PowerSTEP01_Library |
| STEP400 の開発・単体試験のスケッチ | `../STEP400_dev/` | なし |
| 試験手順、ブレーキのタイミング図、BEMF 曲線など | `../Documents/` | なし |

## ローカルの資料

| 資料 | 相対パス |
|---|---|
| PowerSTEP01 データシート（**正: DS9836 Rev 8、2024-10**） | `../Ponoor_PowerSTEP01_Library/DS_powerstep01.pdf`。`../../_NewVersion2026/PorjectKnowledge/powerstep01_datasheet.pdf` と `work/datasheets/powerstep01_NewVersion2026.pdf` は同じファイル（MD5 一致）。`../powerstep01.pdf`（`work/datasheets/powerstep01_STEP400folder.pdf`）は旧版（Rev 7、2013）で、使わない |
| PowerSTEP01 データシートのテキスト抜粋 | `../Ponoor_PowerSTEP01_Library/DS_powerSTEP01_excerpt.md`（Rev 8 から `pdftotext -layout`。ライブラリ保守用で、SPI タイミング・7.6・7.16/7.17・10 章・11 章だけ。絶対最大定格、ロジック I/O の特性、STCK のタイミング、ピン機能、7.7.5、7.14 は入っていないので PDF を見る） |
| Trinamic（TMC2240 など）の調査、TMC2240 データシート | `../../_NewVersion2026/` |
| 2026 年春の戦略レビュー（ESP32-S3、PoE++、ドライバのデュアル戦略の提言） | `../../_NewVersion2026/PorjectKnowledge/step400_strategic_roadmap.md`、`../../260612_Update_phase_1/` |
| STEP シリーズの概要 | `../../step-series-unified-firmware/step-series-knowledge-base.md` |
