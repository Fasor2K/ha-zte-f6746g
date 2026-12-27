import json,hashlib,base64,ssl,threading,secrets,urllib.parse,subprocess,tempfile
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from cryptography.hazmat.primitives.asymmetric import rsa,padding
from cryptography.hazmat.primitives import serialization as S
from custom_components.zte_f6746g import api
priv=rsa.generate_private_key(public_exponent=65537,key_size=2048)
KEY=base64.b64encode(priv.public_key().public_bytes(S.Encoding.DER,S.PublicFormat.SubjectPublicKeyInfo)).decode()
def D(t,k,v):
    d=api._cipher(k,v).decryptor();return (d.update(base64.b64decode(t))+d.finalize()).rstrip(b'\0').decode()
st={}
def reset():
    st.clear();st.update(mode='ok',sess=False,n=0,tok='',logouts=0,wifi=[dict(MACAddress='AA:BB:CC:00:00:01',HostName='iPhone',AliasName='',IPAddress='192.168.1.50'),dict(MACAddress='AA:BB:CC:00:00:02',HostName='Shelly',AliasName='Luce',IPAddress='192.168.1.51')],wired=[dict(MACAddress='AA:BB:CC:00:00:03',HostName='',AliasName='',IPAddress='192.168.1.143')],missing=(),tags=[],posts=[],same='0',write='ok',lag=0,overlap=0,fresh=False,
        radio={'mainssid':[dict(Band='2.4GHz',Enable='1',RadioStatus='1',ESSID='rete',Channel='1',ChannelInUsed='1',BandWidthInUsed='40MHz'),dict(Band='5GHz',Enable='1',RadioStatus='1',ESSID='rete',Channel='36',ChannelInUsed='36',BandWidthInUsed='160MHz')],'guestssid':[dict(Band='2.4GHz',Enable='1',RadioStatus='1',ESSID='ospiti'),dict(Band='5GHz',Enable='0',RadioStatus='1',ESSID='ospiti')]},
        usb={'data':[dict(VolumeName='disco',ParStatus='Mounted',Percentage='17.9')],'diskUsagePercent':'17.9','freeDiskSpace':'382.2 GB','totalCapacity':'465.7 GB'})
class H(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def log_message(s,*a):pass
    def out(s,b,ck=None):
        b=b.encode();s.send_response(200);s.send_header('Content-Length',str(len(b)))
        if ck:s.send_header('Set-Cookie','SID_HTTPS_=%s; path=/; HttpOnly; Secure'%ck)
        s.end_headers();s.wfile.write(b)
    def rep(s,code,data):
        t=st['tok']=secrets.token_hex(12); s.out(json.dumps({'code':code,'_sessionToken':t,'errPara':'','data':api.encode_para(json.dumps(data),t,t[::-1])}))
    def h(s,body=None):
        q=urllib.parse.parse_qs(urllib.parse.urlparse(s.path).query);tag=q.get('_tag',[''])[0]
        if not tag: return s.out('<html>',ck='abc')
        assert 'abc' in s.headers.get('Cookie','')
        if body is not None:
            f={k:v[0] for k,v in urllib.parse.parse_qs(body).items()}
            k,v=priv.decrypt(base64.b64decode(f.pop('encode')),padding.PKCS1v15()).decode().split('+')
            f={a:D(b,k,v) for a,b in f.items()}; assert f['_sessionTOKEN']==st['tok']
        if tag=='login_token_v2': return s.rep(0,{'token':'555'})
        if tag=='login':
            st['n']+=1
            if st['mode']=='busy': return s.rep(1,{'loginErrType':'e_exceed_max_user_preempt'})
            if st['mode']=='lock': return s.rep(1,{'loginErrType':'e_login_locked_tips','lockingTime':60})
            if f['Password']==hashlib.sha256('pà55'.encode()+b'555').hexdigest(): st['overlap']+=st['sess'];st['sess']=True;st['fresh']=False;return s.rep(0,{})
            return s.rep(1,{'loginErrType':'e_invalid_user_pwd'})
        if tag=='logout': st['sess']=False;st['logouts']+=1;return s.rep(0,{})
        if not st['sess']: return s.rep(-1,{})
        if body is not None: return s.write(tag,f)
        st['tags'].append(tag); st['fresh']=True
        if tag=='homeguestwifi':
            if st['lag']: st['lag']-=1; return s.rep(-1,{})
            return s.rep(0,{'SameSetting':st['same'],'wlanap':[dict(r,_InstID='AP'+r['Band'],_InstID_PSK='PSK'+r['Band'],KeyPassphrase='segreta') for r in st['radio']['guestssid']]})
        # startenv risponde solo con il suo tipo, come sul router vero.
        if tag in st['missing'] or (tag=='startenv')!=(q['_type'][0]=='vpHiddenData'): return s.rep(-1000,{'description':'x'})
        s.rep(0,{'sysinfo':{'CPUUsage':'36','MemoryUsage':'28','UpTime':'837762'},'ethstatus':{'Status':'Up','LinkSpeed':'2500','BytesReceived':'162000000000','BytesSent':'58000000000','MACAddress':'02:00:00:00:00:01'},'home_internet':{'1':{'Status':'x'},'ConnType':'0','UpTime':'837499','ethrxrate':'0bps','ethtxrate':'7.8Kbps','IPAddress':'203.0.113.5'},'networkmap_wirelessclients':st['wifi'],'networkmap_wiredclients':st['wired'],'networkmap_router':st['radio'],'usb_status':st['usb'],'voipmodal':{'line1Enable':'2','line1Number':'0','line1Status':'200','line2Enable':'1','line2Number':'','line2Status':'0','logs':[]},'startenv':{'SoftwareVer':'V3.0.10P2N11','HardwareVer':'ZTEF6746GV3.0'}}[tag])
    def write(s,tag,f):
        # Il token del login non vale per scrivere: serve prima una lettura.
        if not st['fresh']: return s.rep(-1452,{})
        f.pop('_sessionTOKEN'); st['posts'].append((tag,f)); w=st['write']
        if w=='reject': return s.rep(-5,{})
        if tag=='homeguestwifi' and w!='ignore':
            for r in st['radio']['guestssid']:
                if st['same']=='1' or f['_InstID']=='AP'+r['Band']: r['Enable']=f['Enable']
        if w=='drop': s.close_connection=True; return
        s.rep(-1452 if w=='late' else 0,{})
    def do_GET(s): s.h()
    def do_POST(s): s.h(s.rfile.read(int(s.headers['Content-Length'])).decode())
def cert(ctx):
    # Certificato autofirmato creato al momento: nessuna chiave nel repository.
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-keyout',d+'/k','-out',d+'/c','-subj','/CN=router','-days','2'],check=True,capture_output=True)
        ctx.load_cert_chain(d+'/c',d+'/k')
def start():
    srv=ThreadingHTTPServer(('127.0.0.1',0),H);srv.daemon_threads=True;c=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);cert(c);srv.socket=c.wrap_socket(srv.socket,server_side=True)
    threading.Thread(target=srv.serve_forever,daemon=True).start();return srv
