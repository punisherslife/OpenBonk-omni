using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using System.Text.Json;
if(args.Length!=3)throw new ArgumentException("OpenBonk root, OmniBonk root, output JSON");
var game=Path.Combine(args[0],"unity/OpenBonk/Assets/Scripts");var patches=Path.Combine(args[1],"src/plugin/Patches");
var index=new Dictionary<string,List<(string File,TypeDeclarationSyntax Type)>>();
foreach(var file in Directory.EnumerateFiles(game,"*.cs",SearchOption.AllDirectories)){
    var root=CSharpSyntaxTree.ParseText(File.ReadAllText(file)).GetRoot();foreach(var t in root.DescendantNodes().OfType<TypeDeclarationSyntax>()){
        if(!index.TryGetValue(t.Identifier.Text,out var matches))index[t.Identifier.Text]=matches=new();matches.Add((Path.GetRelativePath(game,file),t));
    }
}
string? ResolveType(AttributeSyntax attr)=>attr.ArgumentList?.Arguments.Select(a=>a.Expression).OfType<TypeOfExpressionSyntax>().FirstOrDefault()?.Type.ToString();
string? ResolveMethod(AttributeSyntax attr){foreach(var a in attr.ArgumentList?.Arguments??default){var e=a.Expression;if(e is LiteralExpressionSyntax le&&le.Token.Value is string s)return s;if(e is InvocationExpressionSyntax i&&i.Expression.ToString()=="nameof"&&i.ArgumentList.Arguments.Count==1)return i.ArgumentList.Arguments[0].Expression.ToString().Split('.').Last();}return null;}
IEnumerable<AttributeSyntax> Attrs(SyntaxList<AttributeListSyntax> attrs)=>attrs.SelectMany(a=>a.Attributes).Where(a=>a.Name.ToString().EndsWith("HarmonyPatch"));
var rows=new List<object>();var outcomes=new Dictionary<string,int>();var targets=new HashSet<string>();
foreach(var file in Directory.EnumerateFiles(patches,"*.cs",SearchOption.AllDirectories)){
    var root=CSharpSyntaxTree.ParseText(File.ReadAllText(file)).GetRoot();foreach(var m in root.DescendantNodes().OfType<MethodDeclarationSyntax>()){
        var ma=Attrs(m.AttributeLists).ToArray();if(ma.Length==0)continue;var t=m.Ancestors().OfType<TypeDeclarationSyntax>().FirstOrDefault();var ca=t==null?Array.Empty<AttributeSyntax>():Attrs(t.AttributeLists).ToArray();
        var type=ma.Select(ResolveType).FirstOrDefault(x=>x!=null)??ca.Select(ResolveType).FirstOrDefault(x=>x!=null);var method=ma.Select(ResolveMethod).FirstOrDefault(x=>x!=null)??ca.Select(ResolveMethod).FirstOrDefault(x=>x!=null);
        var kind=string.Join(",",m.AttributeLists.SelectMany(x=>x.Attributes).Select(a=>a.Name.ToString()).Where(x=>x is "HarmonyPrefix" or "HarmonyPostfix" or "HarmonyFinalizer" or "HarmonyTranspiler"));
        var candidateFiles=new List<string>();string outcome="unresolved declaration";
        if(type!=null&&method!=null){targets.Add(type+"."+method);var shortType=type.Split('.').Last();if(!index.TryGetValue(shortType,out var candidates))outcome="type not in game source (external or absent)";else{
            foreach(var c in candidates){var exists=c.Type.Members.OfType<MethodDeclarationSyntax>().Any(x=>x.Identifier.Text==method)||c.Type.Members.OfType<PropertyDeclarationSyntax>().Any(x=>method=="get_"+x.Identifier.Text||method=="set_"+x.Identifier.Text);if(exists)candidateFiles.Add(c.File);}
            outcome=candidateFiles.Count switch{0=>"method not declared on matching source type",1=>"name match (signature unverified)",_=>"ambiguous name match"};
        }}
        outcomes[outcome]=outcomes.GetValueOrDefault(outcome)+1;rows.Add(new{patch=Path.GetRelativePath(patches,file),handler=m.Identifier.Text,kind,type,method,outcome,candidateFiles});
    }
}
File.WriteAllText(args[2],JsonSerializer.Serialize(new{limitations="Name-only syntax audit; overload, inherited member, field visibility, runtime behavior and Unity engine APIs need verification.",patchHandlers=rows.Count,uniqueTargets=targets.Count,outcomes,rows},new JsonSerializerOptions{WriteIndented=true}));Console.WriteLine(JsonSerializer.Serialize(new{patchHandlers=rows.Count,uniqueTargets=targets.Count,outcomes}));
