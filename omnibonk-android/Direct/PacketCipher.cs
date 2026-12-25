using System;
using System.Buffers.Binary;
using System.Security.Cryptography;

namespace OmniBonk.Direct;

// Transport-only prototype. Encrypt-then-MAC with independent directional keys.
// A unique client and host nonce make every connection's keys distinct.
internal sealed class PacketCipher : IDisposable
{
    const int TagLength = 32;
    const int HeaderLength = 25; // sequence (8), lane (1), IV (16)
    const int MaxPlaintext = 32768;
    readonly byte[] encryptionKey, macKey;
    readonly ulong[] sent = new ulong[16];
    readonly ulong[] highest = new ulong[16];
    const int ReplayWidth=8192;
    const int ReplayWords=ReplayWidth/64;
    readonly ulong[,] seen = new ulong[16,ReplayWords];
    readonly Aes aes = Aes.Create();
    readonly HMACSHA256 hmac;
    readonly RandomNumberGenerator rng = RandomNumberGenerator.Create();
    public PacketCipher(byte[] secret, byte[] clientNonce, byte[] hostNonce, bool hostToClient)
    {
        var context = new byte[65];
        Buffer.BlockCopy(clientNonce,0,context,0,32); Buffer.BlockCopy(hostNonce,0,context,32,32);
        context[64] = hostToClient ? (byte)1 : (byte)2;
        using var root = new HMACSHA256(secret);
        var prk = root.ComputeHash(context);
        using var expand = new HMACSHA256(prk);
        encryptionKey = expand.ComputeHash(new byte[]{1}); macKey = expand.ComputeHash(new byte[]{2});
        Array.Clear(prk,0,prk.Length);
        aes.Key = encryptionKey; aes.Mode = CipherMode.CBC; aes.Padding = PaddingMode.PKCS7;
        hmac = new HMACSHA256(macKey);
    }
    public byte[] Seal(byte lane, byte[] plain)
    {
        if (lane >= sent.Length || plain.Length > MaxPlaintext) throw new ArgumentOutOfRangeException();
        if (sent[lane] == ulong.MaxValue) throw new InvalidOperationException("Sequence exhausted");
        byte[] iv = new byte[16]; rng.GetBytes(iv);
        using var enc = aes.CreateEncryptor(encryptionKey,iv);
        byte[] ciphertext = enc.TransformFinalBlock(plain,0,plain.Length);
        byte[] packet = new byte[HeaderLength+ciphertext.Length+TagLength];
        BinaryPrimitives.WriteUInt64LittleEndian(packet.AsSpan(0,8),++sent[lane]); packet[8]=lane;
        Buffer.BlockCopy(iv,0,packet,9,16); Buffer.BlockCopy(ciphertext,0,packet,HeaderLength,ciphertext.Length);
        var tag = hmac.ComputeHash(packet,0,packet.Length-TagLength); Buffer.BlockCopy(tag,0,packet,packet.Length-TagLength,TagLength);
        return packet;
    }
    public bool TryOpen(byte lane, byte[] packet, out byte[]? plain)
    {
        plain = null;
        if (lane >= sent.Length || packet.Length < HeaderLength+16+TagLength || packet.Length > HeaderLength+MaxPlaintext+16+TagLength || packet[8]!=lane) return false;
        int ciphertextLength=packet.Length-HeaderLength-TagLength;
        if (ciphertextLength%16!=0) return false;
        var tag=hmac.ComputeHash(packet,0,packet.Length-TagLength);
        if(!FixedEquals(tag,packet,packet.Length-TagLength))return false;
        ulong seq=BinaryPrimitives.ReadUInt64LittleEndian(packet.AsSpan(0,8));
        if (seq==0) return false;
        ulong delta=seq>highest[lane]?0:highest[lane]-seq;
        int slot=(int)(seq%ReplayWidth);
        if(seq<=highest[lane] && (delta>=ReplayWidth || (seen[lane,slot/64]&(1UL<<(slot%64)))!=0))return false;
        try {
            var iv=new byte[16];Buffer.BlockCopy(packet,9,iv,0,16);
            using var dec=aes.CreateDecryptor(encryptionKey,iv);
            plain=dec.TransformFinalBlock(packet,HeaderLength,ciphertextLength);
            if(plain.Length>MaxPlaintext){plain=null;return false;}
        } catch(CryptographicException){return false;}
        if(seq>highest[lane]){
            ulong shift=seq-highest[lane];
            if(shift>=ReplayWidth){for(int i=0;i<ReplayWords;i++)seen[lane,i]=0;}
            else for(ulong i=1;i<=shift;i++) {int expired=(int)((highest[lane]+i)%ReplayWidth);seen[lane,expired/64]&=~(1UL<<(expired%64));}
            highest[lane]=seq;
        }
        seen[lane,slot/64]|=1UL<<(slot%64);
        return true;
    }
    internal static bool FixedEquals(byte[] expected,byte[] source,int offset)
    {
        if(offset<0||source.Length-offset!=expected.Length)return false;
        int diff=0;for(int i=0;i<expected.Length;i++)diff|=expected[i]^source[offset+i];return diff==0;
    }
    public void Dispose(){aes.Dispose();hmac.Dispose();rng.Dispose();Array.Clear(encryptionKey,0,encryptionKey.Length);Array.Clear(macKey,0,macKey.Length);}
}
