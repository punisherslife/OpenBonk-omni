using System;
using System.Net;
using System.Net.Sockets;

namespace OmniBonk.Direct;

/// <summary>A versioned invitation contains the reachable IPv4 endpoint and a 256-bit bearer secret.
/// Never log it. Reusing an invite retains the same authorization; fresh connection nonces still derive unique keys.</summary>
public static class DirectInvite
{
    const string Prefix="OB1-";
    public static bool IsAddress(string value,out IPAddress? address)
    {
        if(!IPAddress.TryParse(value?.Trim(),out address)||address.AddressFamily!=AddressFamily.InterNetwork) return false;
        byte first=address.GetAddressBytes()[0];
        return first>0 && first<224 && !address.Equals(IPAddress.Any) && !address.Equals(IPAddress.Broadcast);
    }

    public static bool IsPublicAddress(string value,out IPAddress? address)
    {
        if(!IsAddress(value,out address))return false;
        byte[] b=address!.GetAddressBytes();
        return !IPAddress.IsLoopback(address)&&!LanPairing.Private(address)&&!(b[0]==169&&b[1]==254)&&b[0]!=0&&!(b[0]==100&&b[1]>=64&&b[1]<=127)&&!(b[0]==198&&(b[1]==18||b[1]==19))&&!(b[0]==192&&b[1]==0&&(b[2]==0||b[2]==2))&&!(b[0]==198&&b[1]==51&&b[2]==100)&&!(b[0]==203&&b[1]==0&&b[2]==113);
    }

    public static string Encode(string ip,int port,string secret)
    {
        if(!IsAddress(ip,out var address)||port<1||port>65535)throw new ArgumentException("Invalid reachable IPv4 endpoint.");
        var key=Convert.FromBase64String(secret);
        if(key.Length!=32)throw new ArgumentException("Invalid invitation secret.");
        var data=new byte[38];
        Buffer.BlockCopy(address!.GetAddressBytes(),0,data,0,4);
        data[4]=(byte)(port>>8);data[5]=(byte)port;
        Buffer.BlockCopy(key,0,data,6,32);
        return Prefix+Convert.ToBase64String(data).TrimEnd('=').Replace('+','-').Replace('/','_');
    }

    public static bool TryDecode(string value,out string ip,out int port,out string secret)
    {
        ip="";port=0;secret="";
        value=(value??"").Trim();
        if(!value.StartsWith(Prefix,StringComparison.Ordinal)||value.Length!=Prefix.Length+51)return false;
        try
        {
            string body=value.Substring(Prefix.Length).Replace('-','+').Replace('_','/');
            byte[] data=Convert.FromBase64String(body+"=");
            if(data.Length!=38)return false;
            string proposed=new IPAddress(new byte[]{data[0],data[1],data[2],data[3]}).ToString();
            int p=(data[4]<<8)|data[5];
            if(p==0||!IsAddress(proposed,out _))return false;
            string key=Convert.ToBase64String(data,6,32);
            if(!string.Equals(value,Encode(proposed,p,key),StringComparison.Ordinal))return false;
            ip=proposed;port=p;secret=key;return true;
        }
        catch(FormatException){return false;}
    }
}
