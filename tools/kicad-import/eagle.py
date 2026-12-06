"""Helpers for reading Autodesk EAGLE .brd / .sch (XML) and matching them to a KiCad import."""
import collections
import xml.etree.ElementTree as ET


def load(path):
    return ET.parse(path).getroot()


def layer_names(root):
    return {l.get('number'): l.get('name') for l in root.iter('layer')}


def elements(brd):
    """name -> <element>"""
    return {e.get('name'): e for e in brd.find('.//elements')}


def packages(root):
    """(library name, package name) -> <package>  (the URN is ignored; names are unique enough in one file)"""
    out = {}
    for lib in root.iter('library'):
        for p in lib.iter('package'):
            out[(lib.get('name'), p.get('name'))] = p
    return out


def element_package(brd_pk, e):
    return brd_pk[(e.get('library'), e.get('package'))]


def board_nets(brd):
    """signal name -> set of (element, pad)"""
    nets = collections.defaultdict(set)
    for s in brd.find('.//signals'):
        for c in s.iter('contactref'):
            nets[s.get('name')].add((c.get('element'), c.get('pad')))
    return nets


def schematic_nets(sch):
    """net name -> set of (part, pad). Uses the device 'connect' table to turn gate/pin into pad(s).
    Pins without a package (supply symbols) appear as (part, '?pin')."""
    parts = {p.get('name'): p for p in sch.iter('part')}
    devs = {}
    for lib in sch.iter('library'):
        for ds in lib.iter('deviceset'):
            for d in ds.iter('device'):
                m = {}
                for c in d.iter('connect'):
                    m[(c.get('gate'), c.get('pin'))] = c.get('pad').split()
                devs[(lib.get('name'), lib.get('urn'), ds.get('name'), d.get('name') or '')] = m
    nets = collections.defaultdict(set)
    for n in sch.iter('net'):
        for pr in n.iter('pinref'):
            p = parts[pr.get('part')]
            m = devs.get((p.get('library'), p.get('library_urn'), p.get('deviceset'), p.get('device') or ''))
            pads = m.get((pr.get('gate'), pr.get('pin'))) if m else None
            if pads:
                for pd in pads:
                    nets[n.get('name')].add((pr.get('part'), pd))
            else:
                nets[n.get('name')].add((pr.get('part'), '?' + pr.get('pin')))
    return nets


def kicad_ref_to_eagle(ref, eagle_names):
    """KiCad's EAGLE importer appends '0' to names that do not end with a digit (ID -> ID0)
    and prefixes 'UNK' to names that do not start with a letter (3.3V -> UNK3.3V0)."""
    if ref in eagle_names:
        return ref
    r = ref
    if r.startswith('UNK') and r != 'UNK':
        r = r[3:]
    if r.endswith('0') and r[:-1] in eagle_names:
        return r[:-1]
    if r in eagle_names:
        return r
    return None


def kicad_net_name(eagle_name):
    """EAGLE '!RESET' (overbar) becomes '~{RESET}' in KiCad."""
    if eagle_name.startswith('!'):
        return '~{' + eagle_name[1:] + '}'
    return eagle_name
