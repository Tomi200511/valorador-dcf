from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
import re
from types import SimpleNamespace

import pytest
from groq_byok_view import markup
import mesa_groq_public as public
from finance_ai_help import packet

AT = datetime(2026,12,19,10,9,tzinfo=timezone.utc)
CLIENT = 'a'*32


def fixture(mode='report'):
    data=packet('inputs','Fecha de corte y periodos',AT.date())
    data['only_private_mock']='private user CSV XYZ'
    data['modes'][mode]=data['modes'].pop('definitions')
    return data


def answer(value):
    return {'choices':[{'finish_reason':'stop','message':{'content':json.dumps(value)}}]}


def test_fixed_request_and_static_output(monkeypatch):
    sent=[]
    def redis(*command):
        assert 'private user CSV XYZ' not in str(command)
        return 'reserved' if len(command)>8 else 'ok'
    def groq(request):
        sent.append(request)
        return answer({'field':['definicion']}),0
    data=fixture()
    plan=public.generate(SimpleNamespace(redis=redis,groq=groq),data,'report',CLIENT,now=AT)
    data.pop('only_private_mock')
    assert 'private user CSV XYZ' not in json.dumps(sent)
    assert sent[0]['model']=='openai/gpt-oss-120b'
    assert public.request_body(fixture('business'),'business')['model']=='openai/gpt-oss-20b'
    assert sent[0]['response_format']['json_schema']['strict']
    html=markup(data,'report','Informe',public_selection=plan)
    assert "connect-src &#x27;none&#x27;" in html or 'connect-src &amp;#x27;none&amp;#x27;' in html
    assert 'type=&quot;password&quot;' not in html and 'id=&quot;go&quot;' not in html
    assert 'Imprimir o guardar PDF' in html


@pytest.mark.parametrize('reply',['daily_limit','session_limit','provider_limit','busy','anything',None,42])
def test_rejected_reservation_never_calls_groq(reply):
    def never(_:dict):
        pytest.fail('No provider requests without an atomic reservation')
    with pytest.raises(public.PublicUnavailable):
        public.generate(SimpleNamespace(redis=lambda *args:reply,groq=never),fixture(),'report',CLIENT,now=AT)


def test_429_not_retried_and_gates_following_calls():
    calls=[]
    def redis(*args):
        if len(args)>8:return 'provider_limit' if calls else 'reserved'
        assert args[-1]==67
        return 'ok'
    def groq(request):
        calls.append(request)
        return None,67
    settings=SimpleNamespace(redis=redis,groq=groq)
    for _ in range(2):
        with pytest.raises(public.PublicUnavailable,match='provider_limit'):
            public.generate(settings,fixture(),'report',CLIENT,now=AT)
    assert len(calls)==1


@pytest.mark.parametrize('selection',[{'field':['other']},{'other':['definicion']}, {'field':['definicion','definicion']},{'field':[]},None])
def test_untrusted_results_fail_closed(selection):
    settings=SimpleNamespace(redis=lambda *args:'reserved' if len(args)>8 else 'ok',groq=lambda _: (answer(selection),0))
    with pytest.raises(public.PublicUnavailable,match='unavailable'):
        public.generate(settings,fixture(),'report',CLIENT,now=AT)


def test_exact_cap_in_lua_across_clients_and_restarts():
    fake=pytest.importorskip('fakeredis')
    pytest.importorskip('lupa')
    server=fake.FakeServer()
    calls=[]
    def wrap():
        redis=fake.FakeRedis(server=server,decode_responses=True)
        def groq(request):
            calls.append(request)
            return answer({'field':['definicion']}),0
        return SimpleNamespace(redis=lambda *args:redis.execute_command(*args),groq=groq)
    result=public.generate(wrap(),fixture(),'report',CLIENT,now=AT)
    assert result=={'field':['definicion']}
    for i in range(1,3):
        public.generate(wrap(),fixture(),'report',CLIENT,now=AT+timedelta(minutes=i))
    with pytest.raises(public.PublicUnavailable,match='session_limit'):
        public.generate(wrap(),fixture(),'report',CLIENT,now=AT+timedelta(minutes=3))
    for i in range(3,30):
        public.generate(wrap(),fixture(),'report',f'{i:032x}',now=AT+timedelta(minutes=i))
    def attempt(i):
        with pytest.raises(public.PublicUnavailable,match='daily_limit'):
            public.generate(wrap(),fixture(),'report',f'{i:032x}',now=AT+timedelta(minutes=i))
    with ThreadPoolExecutor(max_workers=8) as exe:
        list(exe.map(attempt,range(30,60)))
    assert len(calls)==30
    public.generate(wrap(),fixture(),'report',CLIENT,now=AT+timedelta(days=1))
    assert len(calls)==31
