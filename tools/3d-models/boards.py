"""Which 3D model goes on which footprint, per board.

Entry per footprint name:
  ("custom", "<file>.step")                      model made by parts/*.py (origin = footprint origin)
  ("kicad", "<Lib>/<Name>", {r1 pad: std pad}, rotate_z, (dx, dy))
                                                 KiCad standard model; rotate/offset from fit_kicad.py
  (None, "<reason>")                             no model (logos, holes, DNP, ...)

For "kicad" entries the transform is filled in by `fit_kicad.py --write` (do not edit by hand).
"<Lib>/<Name>" is a footprint of the KiCad 10 library; its own (model ...) line gives the STEP file;
the name map says which pads must coincide (pin 1 / cathode / tab), so polarity is checked too.
"""

NONE_LOGO = (None, "logo / marking")
NONE_HOLE = (None, "hole / fiducial / test point")

STEP400_R1 = {
    # --- custom models (tools/3d-models/parts) ---
    "691321300004": ("custom", "Kangnex_WJ15EDGVC-3.81-4P.step"),
    "WJ25C-B-7.62-2P": ("custom", "Kangnex_WJ25C-B-7.62-2P.step"),
    "61200621621": ("custom", "Ckmtw_B-3000S06P-0110.step"),
    "HR871181A": ("custom", "HanRun_HR871181A.step"),
    "POWERJACK_SLOT": ("custom", "XKB_DC-005-5A-2.0.step"),
    "USB-C_USB2.0-TYPE-C": ("custom", "XKB_U262-161N-4BVC11.step"),
    "TF-115K": ("custom", "XUNPU_TF-115K.step"),
    "CTS-219-08": ("custom", "kangshen_DSIC08LSGET.step"),
    "SKRP": ("custom", "ALPS_SKRPABE010.step"),
    "L5045_L": ("custom", "cjiang_FNR5040S150MT.step"),
    "IC_POWERSTEP01_VIA": ("custom", "ST_POWERSTEP01.step"),
    "E5-10,5": ("custom", "Rubycon_100PX100MEFC10X16.step"),
    "B3B-XASK-1": ("custom", "JST_B03B-XASK-1.step"),          # KiCad 10 has no JST XA model
    # --- KiCad standard models ---
    "C0402": ("kicad", "Capacitor_SMD/C_0402_1005Metric", {"1": "1", "2": "2"}, 90, (0, 0)),
    "C0603": ("kicad", "Capacitor_SMD/C_0603_1608Metric", {"1": "1", "2": "2"}, 90, (0, 0)),
    "C0805": ("kicad", "Capacitor_SMD/C_0805_2012Metric", {"1": "1", "2": "2"}, 90, (0, 0)),
    "C1206": ("kicad", "Capacitor_SMD/C_1206_3216Metric", {"1": "1", "2": "2"}, 0, (0, 0)),
    "C1210": ("kicad", "Capacitor_SMD/C_1210_3225Metric", {"1": "1", "2": "2"}, 0, (0, 0)),
    "R0603": ("kicad", "Resistor_SMD/R_0603_1608Metric", {"1": "1", "2": "2"}, 90, (0, 0)),
    "RESC6332X71N": ("kicad", "Resistor_SMD/R_2512_6332Metric", {"1": "1", "2": "2"}, 0, (0, 0)),
    "L0805": ("kicad", "Inductor_SMD/L_0805_2012Metric", {"1": "1", "2": "2"}, 0, (0, 0)),
    "CAY16_LONG_W": ("kicad", "Resistor_SMD/R_Array_Convex_4x0603",
                     {str(i): str(i) for i in range(1, 9)}, 270, (0, 0)),
    "LED-0603": ("kicad", "LED_SMD/LED_0603_1608Metric", {"-": "1", "+": "2"}, 180, (0, 0)),
    "SOD-323": ("kicad", "Diode_SMD/D_SOD-323", {"C": "1", "A": "2"}, 0, (0, 0)),
    "DO-214AC": ("kicad", "Diode_SMD/D_SMA", {"2": "1", "1": "2"}, 180, (0, 0)),  # pad 2 = cathode (silk arrow)
    "SOT23-3": ("kicad", "Package_TO_SOT_SMD/SOT-23", {"1": "1", "2": "2", "3": "3"}, 270, (0, 0.0125)),
    "SOT23-6L": ("kicad", "Package_TO_SOT_SMD/SOT-23-6", {str(i): str(i) for i in range(1, 7)}, 270, (0, 0)),
    # KiCad names both pin 2 and the tab "2": "2&4" pairs them with r1 pin 2 and tab 4
    "SOT223": ("kicad", "Package_TO_SOT_SMD/SOT-223-3_TabPin2", {"1": "1", "2&4": "2", "3": "3"}, 270, (0, 0.0342)),
    "D-PAK_TO252AA": ("kicad", "Package_TO_SOT_SMD/TO-252-2", {"1": "1", "3": "3"}, 270, (0, 0.24)),
    "TQFP-48": ("kicad", "Package_QFP/TQFP-48_7x7mm_P0.5mm", {str(i): str(i) for i in range(1, 49)}, 0, (0, 0)),
    "TQFP48-LONG": ("kicad", "Package_QFP/TQFP-48_7x7mm_P0.5mm", {str(i): str(i) for i in range(1, 49)}, 0, (0, 0)),
    "SOIC127P600X100-9N": ("kicad", "Package_SO/HTSOP-8-1EP_3.9x4.9mm_P1.27mm_EP2.4x3.2mm",
                           {str(i): str(i) for i in range(1, 9)}, 0, (0, 0)),
    "CRYSTAL-3.2-2.5": ("kicad", "Crystal/Crystal_SMD_3225-4Pin_3.2x2.5mm",
                        {"1": "1", "2": "2", "3": "3", "4": "4"}, 0, (0, 0)),
    "FC-135": ("kicad", "Crystal/Crystal_SMD_3215-2Pin_3.2x1.5mm", {"P$1": "1", "P$2": "2"}, 180, (0, 0)),  # not polarised
    "SG5032": ("kicad", "Oscillator/Oscillator_SMD_EuroQuartz_XO53-4Pin_5.0x3.2mm",   # Epson SG-5032: same 5.0 x 3.2 body
               {"1": "1", "2": "2", "3": "3", "4": "4"}, 90, (0, 0)),
    "20021121-00010C4LF": ("kicad", "Connector_PinHeader_1.27mm/PinHeader_2x05_P1.27mm_Vertical_SMD",
                           {f"P${i}": str(i) for i in range(1, 11)}, 270, (0, 0)),
    # --- no model ---
    "1X06-SMD-FEMALE": (None, "DNP (J8, not mounted)"),
    "B4B-XASK-1": (None, "DNP (CN7, CN8, CN11, CN12, not mounted)"),
    "STANDOFF-ELECTRICAL": NONE_HOLE,
    "NPTH_D2.05": NONE_HOLE,
    "NPTH_D4": NONE_HOLE,
    "TESTPOINT_D1.6": NONE_HOLE,
    "FIDUCIAL_MARKER_PBAN": NONE_HOLE,
    "PONOOR_LOGO_6MM": NONE_LOGO,
    "STEP400_LOGO_6MM": NONE_LOGO,
    "CE_3MM": NONE_LOGO,
    "WEEE_6MM": NONE_LOGO,
}

# STEP800 r1: imported into KiCad (plan M12, 2026-12-06). Footprints of step800_r1.pretty; two
# names come in two shapes on this board and were split by export_footprints.py:
# LED-0603 (Seeed, 3.3V / L / TX / RX) and LED-0603_SparkFun-LED (FLAG1-8, BUSY1-8),
# TSSOP16 (U1) and TSSOP16_SparkFun-IC-Logic (U3). See PCB["step800_r1"]["footprint_by_ref"].
# KiCad standard entries are copied from STEP400 where the footprint is the same; run
# fit_kicad.py step800_r1 --write to (re)compute every transform on this board's footprints.
STEP800_R1 = {
    # --- custom models (tools/3d-models/parts) ---
    "691321300004": ("custom", "Kangnex_WJ15EDGVC-3.81-4P.step"),
    "WJ25C-B-7.62-2P": ("custom", "Kangnex_WJ25C-B-7.62-2P.step"),
    "61201021621": ("custom", "BOOMELE_2.54-2x5P.step"),
    "HR871181A": ("custom", "HanRun_HR871181A.step"),
    "POWERJACK_SLOT": ("custom", "XKB_DC-005-5A-2.0.step"),
    "USB-C_USB2.0-TYPE-C": ("custom", "XKB_U262-161N-4BVC11.step"),
    "TF-115K": ("custom", "XUNPU_TF-115K.step"),
    "CTS-219-08": ("custom", "kangshen_DSIC08LSGET.step"),
    "SKRP": ("custom", "ALPS_SKRPABE010.step"),
    "CONV_P78E05-1000": ("custom", "CUI_P78E05-1000.step"),
    "B3B-XASK-1": ("custom", "JST_B03B-XASK-1.step"),          # KiCad 10 has no JST XA model
    # --- KiCad standard models ---
    "C0402": ("kicad", "Capacitor_SMD/C_0402_1005Metric", {"1": "1", "2": "2"}, 90, (0, 0)),
    "C0603": ("kicad", "Capacitor_SMD/C_0603_1608Metric", {"1": "1", "2": "2"}, 90, (0, 0)),
    "C0805": ("kicad", "Capacitor_SMD/C_0805_2012Metric", {"1": "1", "2": "2"}, 90, (0, 0)),
    "C1206": ("kicad", "Capacitor_SMD/C_1206_3216Metric", {"1": "1", "2": "2"}, 0, (0, 0)),
    "R0603": ("kicad", "Resistor_SMD/R_0603_1608Metric", {"1": "1", "2": "2"}, 90, (0, 0)),
    "L0805": ("kicad", "Inductor_SMD/L_0805_2012Metric", {"1": "1", "2": "2"}, 0, (0, 0)),
    "CAY16_LONG_W": ("kicad", "Resistor_SMD/R_Array_Convex_4x0603",
                     {str(i): str(i) for i in range(1, 9)}, 270, (0, 0)),
    "LED-0603": ("kicad", "LED_SMD/LED_0603_1608Metric", {"-": "1", "+": "2"}, 180, (0, 0)),
    "LED-0603_SparkFun-LED": ("kicad", "LED_SMD/LED_0603_1608Metric", {"C": "1", "A": "2"}, 90, (0, 0)),
    # Rubycon 50TZV220M10X10.5 (BOM r1.0.1): SMD aluminium electrolytic, 10 x 10.5 mm
    "NICHICON_D10": ("kicad", "Capacitor_SMD/CP_Elec_10x10.5", {"+": "1", "-": "2"}, 180, (0, 0)),
    "SOD-323": ("kicad", "Diode_SMD/D_SOD-323", {"C": "1", "A": "2"}, 0, (0, 0)),
    "SOT23-3": ("kicad", "Package_TO_SOT_SMD/SOT-23", {"1": "1", "2": "2", "3": "3"}, 270, (0, 0.0125)),
    "SOT23-6L": ("kicad", "Package_TO_SOT_SMD/SOT-23-6", {str(i): str(i) for i in range(1, 7)}, 270, (0, 0)),
    "SOT223": ("kicad", "Package_TO_SOT_SMD/SOT-223-3_TabPin2", {"1": "1", "2&4": "2", "3": "3"}, 270, (0, 0.0342)),
    # Q1 (STD35P6LLF6-VB): r1 pads 1 / 2 are the leads, 3 the tab; KiCad leads 1 / 3, tab 2.
    # Fitted on the leads only: lead-to-tab pad pitch is 7.3 on r1 but 6.3 on KiCad's land
    # pattern (0.67 error with the tab included). The leads sit on their pads; the model's tab
    # lands about 1 mm off the r1 tab pad centre, still inside the 5.4 x 6.2 pad (check_pins OK).
    "TO252": ("kicad", "Package_TO_SOT_SMD/TO-252-2", {"1": "1", "2": "3"}, 270, (0, 0.24)),
    "TQFP-48": ("kicad", "Package_QFP/TQFP-48_7x7mm_P0.5mm", {str(i): str(i) for i in range(1, 49)}, 0, (0, 0)),
    "TQFP48-LONG": ("kicad", "Package_QFP/TQFP-48_7x7mm_P0.5mm", {str(i): str(i) for i in range(1, 49)}, 0, (0, 0)),
    "TSSOP16": ("kicad", "Package_SO/TSSOP-16_4.4x5mm_P0.65mm", {str(i): str(i) for i in range(1, 17)}, 270, (0, 0)),
    "TSSOP16_SparkFun-IC-Logic": ("kicad", "Package_SO/TSSOP-16_4.4x5mm_P0.65mm",
                                  {str(i): str(i) for i in range(1, 17)}, 270, (0.05, 0.1)),
    # L6470H: exposed pad 5.5 x 2.8 on the r1 footprint (pad 29). KiCad 10's EP2.85x5.4mm
    # footprint points at a model file that is not shipped; EP3.4x9.5mm has the same body
    # (4.4 x 9.7, 28 x 0.65) and a model. The exposed pad is only on the underside.
    "HTSSOP28_VIA": ("kicad", "Package_SO/HTSSOP-28-1EP_4.4x9.7mm_P0.65mm_EP3.4x9.5mm",
                     {str(i): str(i) for i in range(1, 29)}, 270, (0, 0)),
    "CRYSTAL-3.2-2.5": ("kicad", "Crystal/Crystal_SMD_3225-4Pin_3.2x2.5mm",
                        {"1": "1", "2": "2", "3": "3", "4": "4"}, 0, (0, 0)),
    "FC-135": ("kicad", "Crystal/Crystal_SMD_3215-2Pin_3.2x1.5mm", {"P$1": "1", "P$2": "2"}, 180, (0, 0)),  # not polarised
    "SG5032": ("kicad", "Oscillator/Oscillator_SMD_EuroQuartz_XO53-4Pin_5.0x3.2mm",   # 5.0 x 3.2 body
               {"1": "1", "2": "2", "3": "3", "4": "4"}, 90, (0, 0)),
    "20021121-00010C4LF": ("kicad", "Connector_PinHeader_1.27mm/PinHeader_2x05_P1.27mm_Vertical_SMD",
                           {f"P${i}": str(i) for i in range(1, 11)}, 270, (0, 0)),
    # --- no model ---
    "1X06-SMD-FEMALE": (None, "DNP (J3, not mounted)"),
    "B4B-XASK-1": (None, "DNP (CN1-CN4, CN9-CN12, NO MOUNT in the BOM)"),
    "STANDOFF-ELECTRICAL": NONE_HOLE,
    "NPTH_D2.05": NONE_HOLE,
    "NPTH_D3.2": NONE_HOLE,
    "NPTH_D4": NONE_HOLE,
    "TESTPOINT_D1.6": NONE_HOLE,
    "TESTPOINT_3X1": NONE_HOLE,
    "PAD.03X.05": NONE_HOLE,
    "FIDUCIAL-1X2": NONE_HOLE,
    "PONOOR_LOGO_6MM": NONE_LOGO,
    "STEP800_LOGO_L_16MM": NONE_LOGO,
    "CE_5MM": NONE_LOGO,
    "WEEE_13MM": NONE_LOGO,
}

# board -> (pad source, default path relative to the STEP400mk2 repository)
BOARDS = {
    "step400_r1": (STEP400_R1, "kicad", "../STEP400_git/hardware/step400_r1/step400_r1.pretty"),
    "step800_r1": (STEP800_R1, "kicad", "../../STEP800/STEP800_git/hardware/step800_r1/step800_r1.pretty"),
}

# Board-side settings for prepare_board.py (plan 5.5, step 4)
#   lib:   project footprint library the board footprints are linked to
#   rails: y ranges (KiCad coordinates, mm) of the panel rails; None = open end
#   dnp:   references not mounted (missing from the BOM or "NO mount"); checked with --bom
#   footprint_by_ref: library footprint for references whose board footprint name is ambiguous
#          (one name, two shapes; split by export_footprints.py)
PCB = {
    "step400_r1": {
        "lib": "step400_r1",
        "rails": [(None, 62.8436), (146.8436, None)],   # board body y 62.8436..146.8436 (84 mm)
        "dnp": ["J8", "R35", "R36",                     # missing from step400_r1.0.1_BOM.csv
                "CN7", "CN8", "CN11", "CN12"],          # "NO mount" in the BOM
    },
    "step800_r1": {
        "lib": "step800_r1",
        "rails": [(None, 65.004), (145.004, None)],     # board body y 65.004..145.004 (80 mm)
        "dnp": ["J3", "R6", "R7",                       # missing from STEP800_r1.0.1_BOM.csv
                "CN1", "CN2", "CN3", "CN4",             # "NO MOUNT" in the BOM
                "CN9", "CN10", "CN11", "CN12"],
        "footprint_by_ref": {
            **{f"{p}{i}": "LED-0603_SparkFun-LED" for p in ("FLAG", "BUSY") for i in range(1, 9)},
            "U3": "TSSOP16_SparkFun-IC-Logic",
        },
    },
}
