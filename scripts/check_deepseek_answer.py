"""Inspect answer grounding without logging credentials or full prompts."""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from src.services import uniview as u

question=sys.argv[1] if len(sys.argv)>1 else '2026 年 8 月 14 日 S-BEC 的氨氮异常是否与上游排口有关？'
state=u.create_session(question)
scope=state['recommended_scope']
u.apply_action(state['session_id'],'configure',{'stations':scope['stations'],'selected_documents':scope['selected_documents']})
if '--all' in sys.argv:
    data,_=u._load()
    u.apply_action(state['session_id'],'configure',{'stations':['S-BEC','S-UP1','S-HHXG','S-BEI','S-BAY','S-WEST'],'selected_documents':[d['id'] for d in data['documents']]})
u.execute(state['session_id'],'spatial')
original=u._generate_answer_text

def checked(prompt,**kwargs):
    try:
        text,provider=original(prompt,**kwargs)
    except Exception as exc:
        print(json.dumps({'generation_error_type':type(exc).__name__}),flush=True)
        raise
    facts=json.loads(prompt.split('\n',1)[1])
    permitted=set(re.findall(r'\d+(?:\.\d+)?',json.dumps(facts,ensure_ascii=False)))
    generated=set(re.findall(r'\d+(?:\.\d+)?',text))
    print(json.dumps({'provider':provider,'length':len(text),'unexpected_numbers':sorted(generated-permitted),
        'citations':sorted(set(re.findall(r'\[\s*(D\d+)\s*\]',text))),'text':text},ensure_ascii=False),flush=True)
    return text,provider

u._generate_answer_text=checked
answer=u.answer_question(state['session_id'])
print(json.dumps({'mode':answer['mode'],'citations':answer['citations']},ensure_ascii=False),flush=True)
