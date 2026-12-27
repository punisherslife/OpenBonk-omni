using System;
using System.Net;
using System.Net.Sockets;
using System.Net.NetworkInformation;
using System.Security.Cryptography;
using System.Text;
using System.Threading.Tasks;

namespace OmniBonk.Direct;

// Unicast only on the local network. The host approves a name and source IP.
// Only then is a fresh room key sent to that guest's ephemeral public key.
// Trust the local Wi-Fi operator. WAN invitations are never used or transmitted here.
public sealed class LanPairing : IDisposable
{
    const int Port=27016;
    readonly Socket socket;
    readonly IPAddress local;
    readonly uint mask;
    readonly string name;
    readonly bool fixture;
    readonly byte[] buffer=new byte[1024];
    readonly string nonce=Guid.NewGuid().ToString("N");
    Task<RSA>? keys;
    IPEndPoint? target;
    string request="",reply="",pending="",secret="",token="";
    double next,deadline,throttle;
    string rejected="";
    public bool Hosting {get;}
    public int GamePort {get;private set;}
    public string Address=>Hosting?local.ToString():target?.Address.ToString()??"";
    public string PeerAddress=>target?.Address.ToString()??"";
    public string Guest {get;private set;}="";
    public bool Pending=>Hosting&&target!=null&&!Approved;
    public bool Approved {get;private set;}
    public bool Declined {get;private set;}
    public bool Requesting=>!Hosting&&target!=null;
    public string RoomSecret=>Approved?secret:throw new InvalidOperationException();
    public static bool Private(IPAddress ip){
        var b=ip.GetAddressBytes();
        return b.Length==4&&(b[0]==10||b[0]==192&&b[1]==168||b[0]==172&&b[1]>=16&&b[1]<=31);
    }
    static uint Number(IPAddress ip){var b=ip.GetAddressBytes();return ((uint)b[0]<<24)|((uint)b[1]<<16)|((uint)b[2]<<8)|b[3];}
    static uint Mask(IPAddress ip){
        try{
            foreach(var nic in NetworkInterface.GetAllNetworkInterfaces())
                foreach(var a in nic.GetIPProperties().UnicastAddresses)
                    if(a.Address.Equals(ip)&&a.IPv4Mask!=null&&Number(a.IPv4Mask)!=0)return Number(a.IPv4Mask);
        }catch(Exception){}
        return 0xffffff00;
    }
    bool Nearby(IPAddress ip)=>fixture?IPAddress.IsLoopback(ip):
        Private(ip)&&!ip.Equals(local)&&(Number(ip)&mask)==(Number(local)&mask)
        &&(Number(ip)&~mask)!=~mask&&(Number(ip)&~mask)!=0;
    static string Clean(string s){
        var result=new StringBuilder();
        foreach(char c in s){if(result.Length>=16)break;if(char.IsLetterOrDigit(c)||c==' '||c=='-'||c=='_')result.Append(c);}
        var clean=result.ToString().Trim();return clean.Length>0?clean:"Player";
    }
    public LanPairing(string address,string player,bool host,int gamePort=27015):this(address,player,host,gamePort,false){}
    internal LanPairing(string address,string player,bool host,int gamePort,bool test){
        local=IPAddress.Parse(address);fixture=test;
        if(!(test?local.Equals(IPAddress.Loopback):Private(local))||gamePort<1||gamePort>65535||gamePort==Port)throw new ArgumentException();
        mask=Mask(local);name=Clean(player);Hosting=host;GamePort=gamePort;
        socket=new Socket(AddressFamily.InterNetwork,SocketType.Dgram,ProtocolType.Udp);
        try{
            socket.Bind(new IPEndPoint(local,host?Port:0));
            socket.Blocking=false;
        }catch{socket.Dispose();throw;}
    }
    public bool Select(string address){
        if(Hosting||Requesting||Declined)return false;
        var parts=address.Trim().Split(':');
        int port=27015;
        if(parts.Length>2||!IPAddress.TryParse(parts[0],out var ip)||ip.ToString()!=parts[0]||!Nearby(ip)
            ||(parts.Length==2&&!int.TryParse(parts[1],out port))||port<1||port>65535||port==Port)return false;
        target=new IPEndPoint(ip,Port);GamePort=port;next=0;
        keys=Task.Run(()=>{var rsa=RSA.Create();try{rsa.KeySize=2048;rsa.ExportParameters(false);return rsa;}catch{rsa.Dispose();throw;}});
        return true;
    }
    void Send(IPEndPoint to,string data){
        try{socket.SendTo(Encoding.UTF8.GetBytes("OB33|"+data),to);}
        catch(SocketException e) when(e.SocketErrorCode==SocketError.WouldBlock||e.SocketErrorCode==SocketError.NoBufferSpaceAvailable){}
    }
    public void Decide(bool accept){
        if(!Hosting||target==null||Approved)throw new InvalidOperationException();
        if(accept){Approved=true;Send(target,reply);}
        else{rejected=token;Send(target,"NO|"+token);ResetRequest();}
    }
    void ResetRequest(){target=null;pending=Guest=reply=secret=token="";}
    public void Poll(double now){
        if(Declined||(!Hosting&&Approved))return;
        if(Hosting&&!Approved&&target!=null&&now>=deadline)ResetRequest();
        if(!Hosting&&now>=next){
            next=now+1;
            if(target!=null&&keys!=null&&keys.IsCompleted){
                if(request.Length==0){
                    var key=keys.GetAwaiter().GetResult().ExportParameters(false);
                    if(key.Modulus?.Length!=256||Convert.ToBase64String(key.Exponent!)!="AQAB")throw new CryptographicException();
                    request="ASK|"+nonce+"|"+GamePort+"|"+name+"|"+Convert.ToBase64String(key.Modulus);
                }
                Send(target,request);
            }
        }
        for(int i=0;i<8&&socket.Poll(0,SelectMode.SelectRead);i++){
            EndPoint source=new IPEndPoint(IPAddress.Any,0);
            int size;
            try{size=socket.ReceiveFrom(buffer,ref source);}
            catch(SocketException){break;}
            var peer=(IPEndPoint)source;
            if(size<8||size>512||!Nearby(peer.Address))continue;
            var data=Encoding.UTF8.GetString(buffer,0,size);
            var p=data.Split('|');
            if(p.Length<3||p[0]!="OB33"||!Guid.TryParseExact(p[2],"N",out _))continue;
            try{
                if(Hosting)HostPacket(peer,p,data,now);
                else if(peer.Port==Port&&p[2]==nonce){GuestPacket(peer,p);if(Approved||Declined)return;}
            }catch(FormatException){}catch(CryptographicException){}
        }
    }
    void HostPacket(IPEndPoint peer,string[] p,string data,double now){
        if(p[1]!="ASK"||p.Length!=6||p[3]!=GamePort.ToString())return;
        if(p[2]==rejected){Send(peer,"NO|"+rejected);return;}
        if(target!=null){
            if(Approved&&peer.Equals(target)&&data==pending)Send(peer,reply);
            return;
        }
        if(now<throttle||p[5].Length!=344)return;
        throttle=now+.25;
        var modulus=Convert.FromBase64String(p[5]);
        if(modulus.Length!=256||(modulus[0]&128)==0)return;
        using var rsa=RSA.Create();
        rsa.ImportParameters(new RSAParameters{Modulus=modulus,Exponent=new byte[]{1,0,1}});
        var key=Convert.FromBase64String(DirectSession.CreateInviteSecret());
        var ciphertext=rsa.Encrypt(key,RSAEncryptionPadding.OaepSHA1);
        reply="KEY|"+p[2]+"|"+Convert.ToBase64String(ciphertext);
        pending=data;token=p[2];secret=Convert.ToBase64String(key);Guest=Clean(p[4]);
        deadline=now+40;target=peer;
    }
    void GuestPacket(IPEndPoint peer,string[] p){
        if(!peer.Equals(target)||request.Length==0)return;
        if(p[1]=="NO"){Declined=true;return;}
        if(p[1]!="KEY"||p.Length!=4||p[3].Length!=344)return;
        var key=keys!.GetAwaiter().GetResult().Decrypt(Convert.FromBase64String(p[3]),RSAEncryptionPadding.OaepSHA1);
        if(key.Length!=32)return;
        secret=Convert.ToBase64String(key);Approved=true;
    }
    public void Dispose(){
        socket.Dispose();
        if(keys!=null){var task=keys;keys=null;task.ContinueWith(t=>{if(t.Status==TaskStatus.RanToCompletion)t.Result.Dispose();else _=t.Exception;});}
        secret=reply=request="";
    }
}
