"""How many Xiaomang tickets one order may contain. Two means two people on the same day."""
from paths import STATE

FILE=STATE/'tickets.txt'
OPTIONS={'1 张':1,'2 张 · 两人同一天':2}
FEE=108

def load():
    try:return 2 if FILE.read_text(encoding='ascii',errors='ignore').strip()=='2' else 1
    except OSError:return 1

def save(count):
    if count not in OPTIONS.values():raise ValueError('Unsupported ticket count')
    FILE.write_text(str(count),encoding='ascii')

def people(count):return '唯一' if count==1 else '两位'
