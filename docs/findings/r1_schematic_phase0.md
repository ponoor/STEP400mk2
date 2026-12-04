# Phase 0: R1・proto_r4 の回路図から確かめたこと

作成: 2026-12-04（同日追記: 5 章 PowerSTEP01 のデータシートで確かめたこと）
方法: Eagle の回路図（XML）を Python で読み、ネットの接続を取り出した（ERC やレイアウトの確認はしていない）。
- R1: `StepperProject/STEP400/STEP400_git/hardware/step400_r1.sch`（`ponoor/STEP400`、develop）
- proto_r4: `StepperProject/STEP400/STEP400_prototype_git/rev4/hardware/step400_proto_r4.sch`（`kanta/STEP400_prototype`）。**引き継ぎの「proto_4 の回路図の場所は未確認」はこれで解消**（関連資料: `STEP400_dev/STEP400_proto_r4/`、BOM、PDF）。基板は同じフォルダの `step400_proto_r4.brd`。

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
| リミット（ADCIN） | コネクタ（CN1〜4 の 2 番）→ 100 Ω（R7〜10）→ ADCIN。コネクタ側に 10 kΩ プルアップ（R31〜34、**プルアップ先は各ドライバの VDDIO = VREG 3.3 V**）、ADCIN 側に 1 µF（C17〜20） | 5 章参照 |
| ホーム（SW） | コネクタ（CN5〜8 の 2 番）→ 100 Ω（R17 等）→ SW、SW 側に 1 µF（C39/40/69/70）。外付けプルアップなし（内部 80 kΩ typ. で VDD へ） | 5 章参照 |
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
  - **ホームスイッチの C**: proto_r4 は 100 nF（C39/40/69/70。デバイス名は 10 nF、値は 100 nF）、R1 は 1 µF。**R1 でホームの応答が約 65 ms 遅い原因は、この 10 倍の変更**（5.2 で時定数を確認）。リミット側の C（C17〜20）も proto_r4 は 100 nF。
  - proto_r4 にあった SETUP スイッチ（PB23）と D30（PB22）は、R1 では DIP スイッチに置き換え。
- 次の手順: KiCad に取り込んだ R1 の PCB と、proto_r4 の `.brd`（`STEP400_prototype_git/rev4/hardware/step400_proto_r4.brd`。`STEP400_dev/STEP400_proto_r4/step400_proto_r4_2020-04-04.zip` にも入っていると思われる）で、USB コネクタ周り・RJ45 シールド・GND のつなぎ方を比べる。波形の測定（Phase 0 の 3）と並行。

## 4. その他の参考資料（`StepperProject/` 内）

| 場所 | 内容 | 用途 |
|---|---|---|
| **`STEP400/Ponoor_PowerSTEP01_Library/DS_powerstep01.pdf`** | **PowerSTEP01 のデータシート DS9836 Rev 8（2024-10、77 ページ）。mk2 の参照先はこれを正とする**（2026-12-04）。`_NewVersion2026/PorjectKnowledge/powerstep01_datasheet.pdf`、`work/datasheets/powerstep01_NewVersion2026.pdf` と同じファイル（MD5 一致） | 定格・タイミング・ピン機能の根拠 |
| `STEP400/Ponoor_PowerSTEP01_Library/DS_powerSTEP01_excerpt.md` | 上の Rev 8 を `pdftotext -layout` で抜き出したテキスト。**ライブラリ保守に要る章だけ**（SPI タイミング（Table 5 の一部）、7.6、7.16/7.17、10 章、11 章のレジスタとコマンド）。表の桁ずれ・上付き文字の平坦化あり。コミットしない（ローカル参照用） | レジスタ・コマンドの検索用。**絶対最大定格、推奨動作条件、ロジック I/O の電気的特性、STCK のタイミング、ピン機能、7.7.5（ステップクロックモード）、7.14（SW）は入っていない** → これらは PDF を見る |
| `STEP400/powerstep01.pdf` | 旧版のデータシート（Rev 7、2013、92 ページ）。使わない | — |
| `STEP400/EM_Brake/` | Brake Board の Eagle（`brakeBoard.sch/.brd`）、BOM、PDF v1.0.1 | Brake Board 互換の確認 |
| `STEP400/r1.0.1_発注/` | R1.0.1 の BOM と実装、見積（50 / 100 枚） | 原価・部品の比較（社外秘） |
| `STEP400/STEP400_dev/` | 試作・単体試験のスケッチ（ADCIN をスイッチに使う試験、W5500 と PowerSTEP の SPI 試験など） | 評価セットの試験コードの参考 |
| `STEP400/Documents/` | 試験手順（`STEP400_test_procedure.md`）、BEMF 曲線、ブレーキのタイミング図 | 評価手順の参考 |
| `_NewVersion2026/` | Trinamic（TMC2240 など）の調査報告、TMC2240 のデータシート | ドライバの代替案（D17）の材料 |
| `_NewVersion2026/PorjectKnowledge/step400_strategic_roadmap.md`、`260612_Update_phase_1/` | 2026 年春の戦略レビュー（ESP32-S3、PoE++、ドライバのデュアル戦略などの提言） | 背景。今回の決定（RP2350、PowerSTEP01）との関係を判断記録に残す |

## 5. PowerSTEP01 のデータシートで確かめたこと（DS9836 Rev 8）

Phase 0 の「残り: SW / ADCIN の絶対最大定格と SPI クロック」の確認結果。

### 5.1 定格と入力の性質

| 項目 | 値 | 出典 |
|---|---|---|
| ロジック入力（CS、CK、SDI、STCK、SW、STBY/RESET）の電圧範囲 | **−0.3〜5.5 V**（絶対最大）。「3.3 V〜5 V 互換の TTL/CMOS 入力」 | Table 1、7.2 |
| VIL / VIH | 0.8 V max / 2 V min | Table 4（Logic） |
| ADCIN の電圧範囲 | **−0.3〜3.6 V**（絶対最大）、推奨 0〜VREG（3.3 V） | Table 1、Table 2 |
| ADCIN の UVLO しきい値（VADC,UVLO） | 1.05 / 1.16 / 1.35 V（min/typ/max）。下回ると UVLO_ADC フラグ（ブリッジは止まらない） | Table 4、8 章 |
| SW の内部プルアップ（VDD へ） | 80 kΩ typ. | Table 4、7.14 |
| STBY/RESET の内部プルダウン | 450 kΩ typ. | Table 4 |
| CS の内部プルアップ | 430 kΩ typ. | Table 4 |
| SDO の出力レベル | VDD に従う（R1 は VDDIO = VREG なので 3.3 V） | 7.2 |
| FLAG、BUSY/SYNC | オープンドレイン | 7.2 |

### 5.2 R1 のスイッチ入力に当てはめると

- **ホーム（SW）**: 100 Ω 経由で SW へ。SW の絶対最大は 5.5 V で、5 V 出力のセンサーを直接つないでも定格内（余裕は 0.5 V）。ただしプルアップは内部の 80 kΩ だけ（R1 は外付けなし）で、1 µF と組むと立ち上がりの時定数は約 80 ms（VIH 2 V に届くまで約 75 ms）。**ホームの応答が約 65 ms 遅いことの説明はこれで定量的にも合う**（C を 100 nF にした proto_r4 は 1/10）。
- **リミット（ADCIN）**: 10 kΩ で 3.3 V（ドライバの VREG）にプルアップ、100 Ω 経由で ADCIN へ。オープンコレクタ（NPN）や接点のスイッチなら定格内。**センサーコネクタの 3 番ピンは 5 V なので、5 V のプッシュプル出力のセンサーをつなぐと ADCIN に約 5 V がかかり、絶対最大 3.6 V を超える**（100 Ω で制限されても、内部の保護ダイオードに 10 mA 前後が流れうる）。現行のマニュアル・対応センサーでこの使い方が想定されているかは未確認。
- mk2 への意味: リミットを MCU の GPIO に移す方針（3.5）の根拠が 1 つ増えた。入力回路は「センサー電源の電圧（D13）まで受けられるクランプ／分圧」を前提にする。

### 5.3 SPI クロック

- データシートの最大: **fCK,MAX = 5 MHz**（tCK high/low 90 ns 以上、tdisCS 625 ns 以上）。
- 現行の値: **4 MHz**。ライブラリ（`Ponoor_PowerSTEP01_Library`、`Ponoor_PowerSTEP01Library.cpp`）の既定値 `_spiClock = 4000000` で、universal firmware（`src/`）は `setSPIClock()` を呼んでいない（grep で確認）。STEP800 の DIP スイッチ用シフトレジスタの SPI も 4 MHz（`boardsSpecific.cpp`）。
- mk2 への意味: ドライバの SPI は 5 MHz が上限なので、RP2350 にしても SPI の転送時間はほぼ変わらない。デイジーチェーン 4 台で 1 コマンド（4 バイト × 4 台）は 4 MHz で約 32 µs ＋ CS の間隔。SPI の負荷を減らすには、転送の回数（STCK で動かす、FLAG / BUSY をピンで見る）を減らすのが効く。

### 5.4 STCK とステップクロックモード（Phase 3 の材料）

- STCK の最小パルス幅: high 300 ns、low 300 ns（→ 理論上の上限は約 1.6 MHz）。
- ステップクロックモードでは STCK の立ち上がりごとに 1 マイクロステップ進み、ABS_POS も更新される。モード中は SPEED = 0、MOT_STATUS は「停止」扱い（BUSY は使えない）。STATUS の STCK_MOD（SCK_MOD）でモードを確認できる。
- 方向は `StepClock(DIR)` コマンドで設定。モードを出ずに方向を変えるには `StepClock` をもう一度送る。定速・位置決め・モーションのコマンドでモードを抜ける（11.2 の StepClock）。
- 未確認（Phase 3 で詳しく読む）: 方向を変えるコマンドと STCK のパルスの順序の条件、モードの切り替えにかかる時間。
