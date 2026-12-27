import asyncio,json,pathlib,pytest
from datetime import timedelta
from unittest.mock import patch
from homeassistant.exceptions import HomeAssistantError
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
def states(hass,e):
    R=er.async_get(hass); return {r.unique_id.split('_',1)[1]:hass.states.get(r.entity_id).state for r in er.async_entries_for_config_entry(R,e.entry_id) if r.domain!='device_tracker'}
NEW={'wifi_24':'on','wifi_5':'on','guest_24':'on','guest_5':'off','wifi_24_channel':'1','wifi_5_channel':'36','wifi_24_width':'40','wifi_5_width':'160','usb_disk':'on','usb_free':'382.2','usb_used':'17.9','voip_1':'on','voip_2':'off'}
async def test_extra(hass):
    e=await setup(hass); s=states(hass,e); assert {k:s[k] for k in NEW}==NEW and len(s)==30
    d,=dr.async_entries_for_config_entry(dr.async_get(hass),e.entry_id); assert (d.sw_version,d.hw_version)==('V3.0.10P2N11','ZTEF6746GV3.0')
    st['tags'].clear(); st['radio']['mainssid'][1]['RadioStatus']='0'; st['radio']['guestssid'][0]['Enable']='0'; st['usb']={'data':[],'diskUsagePercent':'','freeDiskSpace':'','totalCapacity':''}
    await poll(hass,e); s=states(hass,e)
    assert 'startenv' not in st['tags'] and e.runtime_data.data.firmware=='V3.0.10P2N11'
    assert (s['wifi_24'],s['wifi_5'],s['wifi_5_channel'],s['guest_24'],s['usb_disk'],s['usb_free'],s['usb_used'])==('on','off','unknown','off','off','unknown','unknown')
async def test_missing(hass):
    # Letture facoltative assenti: il resto funziona. Una obbligatoria assente e' un errore.
    st['missing']=api.OPTIONAL_TAGS; e=await setup(hass); s=states(hass,e)
    assert e.state.value=='loaded' and s['cpu']=='36' and s['internet']=='on' and {s[k] for k in NEW}=={'unknown'} and st['logouts']==1
    st['missing']=('sysinfo',); await poll(hass,e); assert not e.runtime_data.last_update_success and st['logouts']==2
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
def guest(band,on): return ('homeguestwifi',{'IF_ACTION':'Apply','Enable':on,'_InstID':'AP'+band,'_InstID_PSK':'PSK'+band})
async def call(hass,e,key,service):
    dom='button' if key=='reboot' else 'switch'; ent=er.async_get(hass).async_get_entity_id(dom,D,f'{e.unique_id}_{key}')
    await hass.services.async_call(dom,service,{'entity_id':ent},blocking=True); await hass.async_block_till_done()
@pytest.fixture
def fast():
    with patch.object(api,'CONFIRM_DELAY',0): yield
async def test_guest(hass,fast,caplog):
    e=await setup(hass); assert states(hass,e)['guest']=='on'
    # Bande separate: un comando per ciascuna, e solo per quelle da cambiare.
    await call(hass,e,'guest','turn_off'); assert st['posts']==[guest('2.4GHz','0')] and states(hass,e)['guest']=='off'
    await call(hass,e,'guest','turn_off'); assert len(st['posts'])==1
    await call(hass,e,'guest','turn_on'); s=states(hass,e); assert st['posts'][1:]==[guest('2.4GHz','1'),guest('5GHz','1')] and s['guest']==s['guest_24']==s['guest_5']=='on'
    # Impostazioni comuni: basta il comando sui 2,4 GHz.
    st['same']='1'; st['posts'].clear(); await call(hass,e,'guest','turn_off'); s=states(hass,e); assert st['posts']==[guest('2.4GHz','0')] and s['guest_5']=='off'
    # Risposta persa, token scaduto o letture fallite: conta lo stato riletto.
    for w,lag,srv in (('drop',0,'turn_on'),('late',0,'turn_off'),('ok',0,'turn_on')): st['write']=w; st['lag']=lag; await call(hass,e,'guest',srv); assert states(hass,e)['guest']==srv[5:]
    assert st['logouts']==st['n'] and not st['sess'] and 'segreta' not in caplog.text
async def test_guest_lag(hass,fast):
    e=await setup(hass); O=fake.H.write
    def w(s,*a): st['lag']=3; O(s,*a)
    with patch.object(fake.H,'write',w): await call(hass,e,'guest','turn_off')
    assert len(st['posts'])==1 and states(hass,e)['guest']=='off'
async def test_guest_errors(hass,fast):
    e=await setup(hass)
    for w in ('reject','ignore'):
        st['write']=w; st['posts'].clear()
        with pytest.raises(HomeAssistantError) as x: await call(hass,e,'guest','turn_off')
        assert x.value.translation_key=='command_failed' and len(st['posts'])==1 and states(hass,e)['guest']=='on' and not st['sess']
    st['write']='ok'; st['posts'].clear()
    for r in st['radio']['guestssid']: r.update(Enable='0',RadioStatus='0')
    with pytest.raises(HomeAssistantError): await call(hass,e,'guest','turn_on')
    st['mode']='busy'
    with pytest.raises(HomeAssistantError) as x: await call(hass,e,'guest','turn_on')
    assert x.value.translation_key=='router_busy' and not st['posts'] and st['logouts']==st['n']-1
async def test_reboot(hass,caplog):
    e=await setup(hass)
    await call(hass,e,'reboot','press'); assert st['posts']==[('reboot',{'IF_ACTION':'Restart'})] and not st['sess'] and 'Ultimo avvio' not in caplog.text
    st['write']='drop'; await call(hass,e,'reboot','press'); assert len(st['posts'])==2 and 'Ultimo avvio' in caplog.text
    st['write']='reject'
    with pytest.raises(HomeAssistantError): await call(hass,e,'reboot','press')
    assert len(st['posts'])==3 and st['logouts']==st['n']
async def test_command_login_stops(hass):
    # Dopo un rifiuto o un blocco ne' i comandi ne' le letture ritentano il login.
    e=await setup(hass); st['mode']='lock'; n=st['n']
    for _ in range(3):
        with pytest.raises(HomeAssistantError) as x: await call(hass,e,'reboot','press')
        assert x.value.translation_key=='router_locked'
    await poll(hass,e); assert st['n']==n+1
    st['mode']='ok'; e.runtime_data._locked_until=0; await poll(hass,e); n=st['n']; e.runtime_data.client._password='bad'
    for _ in range(3):
        with pytest.raises(HomeAssistantError) as x: await call(hass,e,'reboot','press')
        assert x.value.translation_key=='invalid_auth'
    await poll(hass,e); assert st['n']==n+1 and not st['posts']
    assert len(hass.config_entries.flow.async_progress())==1
async def test_no_overlap(hass,fast):
    e=await setup(hass); c=e.runtime_data
    await asyncio.gather(c.async_refresh(),c.async_command(lambda:c.client.set_guest(False)),c.async_command(c.client.reboot))
    assert st['overlap']==0 and len(st['posts'])==2 and c.last_update_success
def test_parse():
    from custom_components.zte_f6746g.coordinator import to_gib,to_kbps,parse
    assert (to_kbps('0bps'),to_kbps('7.8Kbps'),to_kbps('44.6Kbps'),to_kbps('12.5Mbps'),to_kbps('x'),to_kbps(None))==(0,7.8,44.6,12500,None,None)
    assert (to_gib('382.2 GB'),to_gib('512 MB'),to_gib('1.5 TB'),to_gib(''),to_gib('1.2.3 GB'),to_gib(None))==(382.2,0.5,1536,None,None,None)
    p=parse({'networkmap_router':{'mainssid':[None,{'Band':'6GHz','Enable':'1'},{'Band':'5GHz','Enable':'1','RadioStatus':'1','BandWidthInUsed':'Auto'}],'guestssid':''},'usb_status':{'data':None},'voipmodal':[]},None)
    assert p.wifi_5 and p.wifi_5_channel is p.wifi_5_width is p.guest_5 is p.usb_disk is p.voip_1 is None
    p=parse({'sysinfo':None,'networkmap_wiredclients':{}},None); assert p.cpu is None and p.internet is None and p.wired_count==0
    t=pathlib.Path('custom_components/zte_f6746g/translations'); k=lambda o,p='':{q for a,b in o.items() for q in (k(b,p+a+'.') if isinstance(b,dict) else {p+a})}
    assert k(json.loads((t/'it.json').read_text()))==k(json.loads((t/'en.json').read_text()))
