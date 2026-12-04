# Phase 0: R1・proto_r4 の回路図から確かめたこと

作成: 2026-12-04
方法: Eagle の回路図（XML）を Python で読み、ネットの接続を取り出した（ERC やレイアウトの確認はしていない）。
- R1: `StepperProject/STEP400/STEP400_git/hardware/step400_r1.sch`（`ponoor/STEP400`、develop）
- proto_r4: `StepperProject/STEP400/STEP400_prototype_git/rev4/hardware/step400_proto_r4.sch`（`kanta/STEP400_prototype`）。**引き継ぎの「proto_4 の回路図の場所は未確認」はこれで解消**（関連資料: `STEP400_dev/STEP400_proto_r4/` の BOM、PDF）。

## 1. 「要確認」だった接続（R1）

| 信号 | R1 の接続 | mk2 への意味 |
|---|---|---|
| PowerSTEP01 `FLAG` | 各軸の **LED（FLAG1〜4）にだけ**つながる。MCU には来ていない | FLAG を MCU・ラッチへ引くのは新規の配線。wired-OR か軸ごとかは自由に決められる |
| PowerSTEP01 `BUSY/SYNC` | 各軸の **LED（BUSY1〜4）にだけ**つながる | 同上 |
| PowerSTEP01 `STCK` | **未接続** | STEP/DIR は新規 |
| PowerSTEP01 `STBY/RST` | 4 台共通で MCU の PB09 へ。**外付けのプルダウンなし**（内部プルダウン頼み、引き継ぎの記述どおり） | 専用 GPIO＋外付けプルダウンに |
| PowerSTEP01 `CS` | 4 台共通（PA02）。SDO→SDI のデイジーチェーン | 継続が第一候補 |
| PowerSTEP01 クロック | 16 MHz 発振器（Q3）→ U5 OSCIN、OSCOUT→次の OSCIN と数珠つなぎ | 継承するなら同じ方式 |
| PowerSTEP01 `VDDIO` | 各ドライバ自身の `VREG`（内部レギュレータ出力）から | ロジックレベルは各ドライバの 3.3 V。MCU の 3.3 V と別系統である点に注意（MCU 電源断時の入力の扱い） |
| W5500 `INTn` | **未接続**（ネット名 `INT` だけ） | INTn の配線は新規 |
| W5500 `RSTn` | MCU の PA04 へ接続済み | — |
| W5500 / SD の SPI | 共通（SERCOM4: PB10 MOSI、PB11 SCK、PA12 MISO）。CS は W5500 = PA18、SD = PA08、SD 検出 = PA05 | 別バスに |
| リミット（ADCIN） | 10 kΩ プルアップ（R31〜34）＋ 1 µF（C17〜20） | — |
| ホーム（SW） | 100 Ω（R17 等）＋ 1 µF（C39/40/69/70） | — |
| ブレーキ EM_1〜4 | PB08 / PA06 / PA15 / PA10 → J7 に直結、プルダウンなし | 引き継ぎの記述どおり |
| デバッグ | J8（CONN_06）に SDA（PA22）・SCL（PA23、4.7 kΩ プルアップ R35/36）・D38（PA13）・3.3 V・5 V | — |

## 2. 電源・USB・接地（R1）

- **VBUS は 5 V ネットに直結**（ダイオード・スイッチなし）。5 V ネットには BD9G341 の出力（L1）、LD1117S33（3.3 V）の入力、**センサーコネクタ CN1〜CN10 の 3 番ピン**、J8 がつながる。→ USB だけをつなぐと、PC の VBUS がセンサーの 5 V まで供給する。外部電源とぶつかる点と合わせて、電源パスの分離（3.6）の根拠。
- USB-C のシェル（S1〜S4）は **GND に直結**。RJ45（マグジャック）のシールド（SHIELD0/1）も **GND に直結**。
- 逆接保護は P-MOSFET（SUD50P08、Q1）＋ツェナー 5.1 V（D1）。BD9G341 の EN はこのゲートのネットに接続。

## 3. proto_r4 と R1 の差（USB 抜去の HardFault の手がかり）

回路図の接続で比べた結果:
- **接地の方式は同じ**: proto_r4 も USB のシェル（SLD）と RJ45 のシールドは GND に直結、VBUS は 5 V に直結。→ **回路図の接続には、USB 抜去の HardFault を説明する差がない**。差はレイアウト（GND のパターン、コネクタの位置・シェルの接続点）、USB コネクタの種類、部品の違いにあると考えられる。
- 差のあった点:
  - USB コネクタ: proto_r4 は `USB`（J1）、R1 は USB-C（CC に 5.1 kΩ 2 本）＋ DC ジャック。
  - R1 で追加: ブレーキ用ヘッダ J7、デバッグ用 J8、I2C プルアップ 4.7 kΩ（R35/36）、リミット用プルアップ 10 kΩ（R31〜34）。
  - **リミットスイッチ**: proto_r4 は MCU の GPIO（PB08 / PA06 / PA15 / PA10 = R1 でブレーキに使っているピン）。R1 で ADCIN に移し、空いたピンをブレーキに回した。
  - **ホームスイッチの C**: proto_r4 は 100 nF（C39/40/69/70。デバイス名は 10 nF、値は 100 nF）、R1 は 1 µF。**R1 でホームの応答が約 65 ms 遅い原因は、この 10 倍の変更**。リミット側の C（C17〜20）も proto_r4 は 100 nF。
  - proto_r4 にあった SETUP スイッチ（PB23）と D30（PB22）は、R1 では DIP スイッチに置き換え。
- 次の手順: KiCad に取り込んだ R1 の PCB と、proto_r4 の `.brd`（`step400_proto_r4_2020-04-04.zip` 内と思われる、未確認）で、USB コネクタ周り・RJ45 シールド・GND のつなぎ方を比べる。波形の測定（Phase 0 の 3）と並行。

## 4. その他の参考資料（`StepperProject/` 内）

| 場所 | 内容 | 用途 |
|---|---|---|
| `STEP400/EM_Brake/` | Brake Board の Eagle（`brakeBoard.sch/.brd`）、BOM、PDF v1.0.1 | Brake Board 互換の確認 |
| `STEP400/STEP400_dev/` | 試作・単体試験のスケッチ（ADCIN をスイッチに使う試験、W5500 と PowerSTEP の SPI 試験など） | 評価セットの試験コードの参考 |
| `STEP400/Documents/` | 試験手順（`STEP400_test_procedure.md`）、BEMF 曲線、ブレーキのタイミング図 | 評価手順の参考 |
| `STEP400/powerstep01.pdf`、`_NewVersion2026/PorjectKnowledge/powerstep01_datasheet.pdf` | PowerSTEP01 のデータシート（版違いの 2 つ） | ローカルで読めるデータシート |
| `_NewVersion2026/` | Trinamic（TMC2240 など）の調査報告、TMC2240 のデータシート | ドライバの代替案（D17）の材料 |
| `_NewVersion2026/PorjectKnowledge/step400_strategic_roadmap.md`、`260612_Update_phase_1/` | 2026 年春の戦略レビュー（ESP32-S3、PoE++、ドライバのデュアル戦略などの提言） | 背景。今回の決定（RP2350、PowerSTEP01）との関係を判断記録に残す |
