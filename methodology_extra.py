"""Add the supplied 20-question test without changing the original bank."""
from pathlib import Path
import json

def extend_methodology_bank(bank):
    path=Path(__file__).parent/'methodology_intro.json'
    if not path.is_file():return bank,{}
    payload=json.loads(path.read_text(encoding='utf8'))
    questions=payload['questions']
    if payload.get('id')!='methodology-intro-20261029' or payload.get('variant')!=6:
        raise ValueError('Әдістеме тестінің белгісі жарамсыз.')
    if [q['number'] for q in bank]!=list(range(1,101)) or [q['number'] for q in questions]!=list(range(101,121)):
        raise ValueError('Әдістеме сұрақтарының реті сәйкес емес.')
    for q in questions:
        if not q['text'] or len(q['options'])!=8 or not all(isinstance(s,str) and s for s in q['options']):
            raise ValueError('Сұрақ немесе жауап нұсқасы толық емес.')
        if not q['correct'] or len(set(q['correct']))!=len(q['correct']) or not all(type(n) is int and 1<=n<=8 for n in q['correct']):
            raise ValueError('Сұрақтың дұрыс жауаптары жарамсыз.')
    return bank+questions,{6:payload['title']}
