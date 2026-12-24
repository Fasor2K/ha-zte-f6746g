import json,pathlib,pytest
from datetime import timedelta
from unittest.mock import patch
from homeassistant.helpers import entity_registry as er, device_registry as dr
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed
from custom_components.zte_f6746g import api, coordinator as co
from . import fake
D='zte_f6746g'
DATA={'host':'127.0.0.1','username':'user','password':'pà55'}
st=fake.st
@pytest.fixture(autouse=True)
def env(enable_custom_integrations, socket_enabled):
    fake.reset(); srv=fake.start(); O=api.RouterClient.__init__
    def init(s,*a): O(s,*a); s._base=f'https://127.0.0.1:{srv.server_port}'
    with patch.object(api.RouterClient,'__init__',init),patch.object(api,'RSA_KEY',fake.KEY): yield
    srv.shutdown(); srv.server_close()
async def setup(hass,pre=None,**o):
    e=MockConfigEntry(domain=D,data=DATA,unique_id='02:00:00:00:00:01',options=o,title='Router');e.add_to_hass(hass)
    if pre: pre(e)
    await hass.config_entries.async_setup(e.entry_id);await hass.async_block_till_done();return e
def enable(hass):
    def f(e):
        for i,n in ((1,'iPhone'),(9,'Vecchio')): er.async_get(hass).async_get_or_create('device_tracker',D,f'aa:bb:cc:00:00:0{i}',config_entry=e,original_name=n,suggested_object_id=n)
    return f
async def poll(hass,e): await e.runtime_data.async_refresh();await hass.async_block_till_done()
async def test_all(hass,caplog):
    er.async_get(hass).async_get_or_create('device_tracker','mobile_app','x',suggested_object_id='iphone')
    e=await setup(hass)
    assert e.state.value=='loaded' and st['logouts']==1 and st['n']==1 and not st['sess']
    for s in sorted(hass.states.async_all(),key=lambda s:s.entity_id): print(s.entity_id,'=',s.state,s.attributes.get('unit_of_measurement',''),'|',s.attributes['friendly_name'])
    tr=[r for r in er.async_entries_for_config_entry(er.async_get(hass),e.entry_id) if r.domain=='device_tracker']
    print([(r.entity_id,r.disabled_by,r.original_name,r.device_id) for r in tr]); assert len(tr)==3 and all(r.disabled_by for r in tr)
    assert er.async_get(hass).async_get('device_tracker.iphone').platform=='mobile_app'
    assert len(dr.async_get(hass).devices)==1
    assert hass.states.get('sensor.router_connected_devices').state=='3'
    assert not [r for r in caplog.records if r.levelno>=30 and 'zte' in r.getMessage() and 'not been tested' not in r.getMessage()],caplog.text
    assert await hass.config_entries.async_unload(e.entry_id)
async def test_presence(hass):
    e=await setup(hass,enable(hass)); s=lambda n:hass.states.get('device_tracker.'+n).state
    assert (s('iphone'),s('vecchio'))==('home','not_home'); print(hass.states.get('device_tracker.iphone'))
    w=st['wifi']; st['wifi']=w[1:]; c=e.runtime_data; base=co.time.monotonic()
    with patch.object(co.time,'monotonic',lambda:base+60): await poll(hass,e)
    assert s('iphone')=='home'
    st['mode']='busy'
    with patch.object(co.time,'monotonic',lambda:base+400): await poll(hass,e)
    assert c.last_update_success and s('iphone')=='home'
    with patch.object(co.time,'monotonic',lambda:base+800): await poll(hass,e)
    assert not c.last_update_success and s('iphone')=='unavailable'
    st['mode']='ok'
    with patch.object(co.time,'monotonic',lambda:base+860): await poll(hass,e)
    assert s('iphone')=='not_home'
    st['wifi']=w
    with patch.object(co.time,'monotonic',lambda:base+920): await poll(hass,e)
    assert s('iphone')=='home'
async def test_auth_stops(hass,freezer):
    e=await setup(hass); n=st['n']; hass.config_entries.async_update_entry(e); e.runtime_data.client._password='bad'
    await poll(hass,e); assert st['n']==n+1
    for _ in range(5):
        freezer.tick(timedelta(seconds=120)); async_fire_time_changed(hass); await hass.async_block_till_done()
    assert st['n']==n+1
    f=hass.config_entries.flow.async_progress(); assert f[0]['context']['source']=='reauth'
    r=await hass.config_entries.flow.async_configure(f[0]['flow_id'],{'username':'user','password':'no'}); assert r['errors']=={'base':'invalid_auth'}
    r=await hass.config_entries.flow.async_configure(f[0]['flow_id'],{'username':'user','password':'pà55'}); assert r['reason']=='reauth_successful'
    await hass.async_block_till_done(); assert e.state.value=='loaded'
async def test_lock(hass):
    e=await setup(hass); st['mode']='lock'; await poll(hass,e); n=st['n']; await poll(hass,e); await poll(hass,e); assert st['n']==n
async def test_flow(hass):
    I=hass.config_entries.flow
    for host,mode,pw,err in (('8.8.8.8','ok','pà55','invalid_host'),('127.0.0.1','busy','pà55','router_busy'),('127.0.0.1','lock','pà55','router_locked'),('127.0.0.1','ok','x','invalid_auth')):
        st['mode']=mode; r=await I.async_init(D,context={'source':'user'}); r=await I.async_configure(r['flow_id'],{**DATA,'host':host,'password':pw}); assert r['errors']=={'base':err}
    r=await I.async_configure(r['flow_id'],DATA); assert r['type']=='create_entry'; await hass.async_block_till_done()
    e=hass.config_entries.async_entries(D)[0]; r=await hass.config_entries.options.async_init(e.entry_id)
    r=await hass.config_entries.options.async_configure(r['flow_id'],{'scan_interval':90,'consider_home':300}); await hass.async_block_till_done()
    assert e.runtime_data.update_interval.seconds==90 and e.runtime_data.consider_home==300
    r=await I.async_init(D,context={'source':'user'}); r=await I.async_configure(r['flow_id'],DATA); assert r['reason']=='already_configured'
def test_parse():
    from custom_components.zte_f6746g.coordinator import to_kbps,parse
    assert (to_kbps('0bps'),to_kbps('7.8Kbps'),to_kbps('44.6Kbps'),to_kbps('12.5Mbps'),to_kbps('x'),to_kbps(None))==(0,7.8,44.6,12500,None,None)
    p=parse({'sysinfo':None,'networkmap_wiredclients':{}},None); assert p.cpu is None and p.internet is None and p.wired_count==0
    t=pathlib.Path('custom_components/zte_f6746g/translations'); k=lambda o,p='':{q for a,b in o.items() for q in (k(b,p+a+'.') if isinstance(b,dict) else {p+a})}
    assert k(json.loads((t/'it.json').read_text()))==k(json.loads((t/'en.json').read_text()))
