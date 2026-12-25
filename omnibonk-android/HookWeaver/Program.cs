using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using System.Text.Json;
using System.Text.RegularExpressions;

// Plan-only by default. Generate guarded source wrappers that call the original
// upstream patch methods, not a reimplementation of their game mechanics.
// A generated candidate is NOT a verified compiled patch. Runtime patches on
// external Unity methods, coroutine MoveNext, overload ambiguity, attributes
// and access-control differences need explicit review rather than guessing.
if(args.Length==4&&args[0]=="--native-access"){NativeAccessPrep.Run(args[1],args[2],args[3]);return;}
if(args.Length==3&&args[0]=="--native-syntax"){NativeSyntaxPrep.Run(args[1],args[2]);return;}
if(args.Length<3||args.Length>5)throw new ArgumentException("game scripts dir, upstream patches dir, output plan JSON, optional generated game output directory, optional exposed patch output directory");
var exposePrivate=args.Length==5;
var exposedByFile=new Dictionary<string,List<MethodDeclarationSyntax>>();
var gameRoot=Path.GetFullPath(args[0]);var patchRoot=Path.GetFullPath(args[1]);
var types=new Dictionary<string,List<(string File,TypeDeclarationSyntax Type)>>();
foreach(var file in Directory.EnumerateFiles(gameRoot,"*.cs",SearchOption.AllDirectories)){
    var tree=CSharpSyntaxTree.ParseText(File.ReadAllText(file));
    foreach(var type in tree.GetRoot().DescendantNodes().OfType<TypeDeclarationSyntax>()){
        if(!types.TryGetValue(type.Identifier.Text,out var matches))types[type.Identifier.Text]=matches=new();matches.Add((file,type));
    }
}
string? ResolveType(AttributeSyntax attr)=>attr.ArgumentList?.Arguments.FirstOrDefault()?.Expression is TypeOfExpressionSyntax t?t.Type.ToString():null;
string[]? ResolveOverload(AttributeSyntax attr){
    var a=attr.ArgumentList?.Arguments.Select(x=>x.Expression).ToArray()??Array.Empty<ExpressionSyntax>();
    int start=Array.FindIndex(a,e=>e is LiteralExpressionSyntax le&&le.Token.Value is string||e is InvocationExpressionSyntax i&&i.Expression.ToString()=="nameof");
    if(start<0||start==a.Length-1)return null;
    var tail=a.Skip(start+1).ToArray();
    if(tail.All(e=>e is TypeOfExpressionSyntax))return tail.Cast<TypeOfExpressionSyntax>().Select(t=>t.Type.ToString()).ToArray();
    if(tail.Length!=1)return null;
    if(tail[0] is CollectionExpressionSyntax c&&c.Elements.All(e=>e is ExpressionElementSyntax ee&&ee.Expression is TypeOfExpressionSyntax))return c.Elements.Cast<ExpressionElementSyntax>().Select(e=>((TypeOfExpressionSyntax)e.Expression).Type.ToString()).ToArray();
    if(tail[0] is ArrayCreationExpressionSyntax ar){if(ar.Initializer!=null&&ar.Initializer.Expressions.All(e=>e is TypeOfExpressionSyntax))return ar.Initializer.Expressions.Cast<TypeOfExpressionSyntax>().Select(t=>t.Type.ToString()).ToArray();if(ar.Initializer==null&&ar.Type.RankSpecifiers.SelectMany(r=>r.Sizes).Any(x=>x.ToString()=="0"))return Array.Empty<string>();}
    if(tail[0] is ImplicitArrayCreationExpressionSyntax ia&&ia.Initializer.Expressions.All(e=>e is TypeOfExpressionSyntax))return ia.Initializer.Expressions.Cast<TypeOfExpressionSyntax>().Select(t=>t.Type.ToString()).ToArray();
    return null;
}
string? ResolveMethod(AttributeSyntax attr){foreach(var a in attr.ArgumentList?.Arguments??default){var e=a.Expression;if(e is LiteralExpressionSyntax le&&le.Token.Value is string s)return s;if(e is InvocationExpressionSyntax i&&i.Expression.ToString()=="nameof"&&i.ArgumentList.Arguments.Count==1)return i.ArgumentList.Arguments[0].Expression.ToString().Split('.').Last();}return null;}
IEnumerable<AttributeSyntax> Attrs(SyntaxList<AttributeListSyntax> attrs)=>attrs.SelectMany(a=>a.Attributes).Where(a=>a.Name.ToString().EndsWith("HarmonyPatch"));
string FullClass(TypeDeclarationSyntax t)=>string.Join(".",t.Ancestors().OfType<BaseNamespaceDeclarationSyntax>().Reverse().Select(n=>n.Name.ToString()).Concat(t.Ancestors().OfType<TypeDeclarationSyntax>().Reverse().Select(n=>n.Identifier.Text)).Append(t.Identifier.Text));
string SimpleType(string t)=>Regex.Replace(t.Replace("global::","").Replace("Il2CppSystem.","System."),@"\b(?:[A-Za-z_][A-Za-z0-9_]*\.)+([A-Za-z_][A-Za-z0-9_]*)", "$1").Replace(" ","").Replace("UInt32","uint").Replace("Int32","int").Replace("Boolean","bool").Replace("Single","float").Replace("String","string");
string StateType(string value,TypeDeclarationSyntax patchClass){
    if(new[]{"bool","int","uint","float","double","long","ulong","short","ushort","byte","sbyte","string","object"}.Contains(value.TrimEnd('?')))return value;
    if(value.Contains(".")&&!value.StartsWith("System.")&&!value.StartsWith("UnityEngine."))return "global::"+string.Join(".",patchClass.Ancestors().OfType<BaseNamespaceDeclarationSyntax>().Reverse().Select(n=>n.Name.ToString()))+"."+value;
    return value;
}
var handlers=new List<Handler>();
foreach(var file in Directory.EnumerateFiles(patchRoot,"*.cs",SearchOption.AllDirectories)){
    var root=CSharpSyntaxTree.ParseText(File.ReadAllText(file)).GetRoot();foreach(var m in root.DescendantNodes().OfType<MethodDeclarationSyntax>()){
        var ma=Attrs(m.AttributeLists).ToArray();var pc=m.Ancestors().OfType<TypeDeclarationSyntax>().FirstOrDefault();if(pc==null)continue;var ca=Attrs(pc.AttributeLists).ToArray();
        var kind=m.AttributeLists.SelectMany(x=>x.Attributes).Select(a=>a.Name.ToString()).FirstOrDefault(x=>x is "HarmonyPrefix" or "HarmonyPostfix" or "HarmonyFinalizer" or "HarmonyTranspiler");
        if(kind==null&&ca.Length>0&&m.Identifier.Text is "Prefix" or "Postfix" or "Finalizer" or "Transpiler")kind="Harmony"+m.Identifier.Text;
        if(kind==null||ma.Length==0&&ca.Length==0)continue;
        var type=ma.Select(ResolveType).FirstOrDefault(x=>x!=null)??ca.Select(ResolveType).FirstOrDefault(x=>x!=null);var method=ma.Select(ResolveMethod).FirstOrDefault(x=>x!=null)??ca.Select(ResolveMethod).FirstOrDefault(x=>x!=null);
        var overload=ma.Select(ResolveOverload).FirstOrDefault(x=>x!=null)??ca.Select(ResolveOverload).FirstOrDefault(x=>x!=null);
        handlers.Add(new Handler(file,pc,m,FullClass(pc),kind,type,method,overload));
    }
}
var rows=new List<object>();var groups=new Dictionary<(string,int),List<Handler>>();var targetMethods=new Dictionary<(string,int),MethodDeclarationSyntax>();
var unresolved=new HashSet<string>();
foreach(var h in handlers){
    if(h.Type==null||h.Method==null){rows.Add(new{handler=h.Id,status="manual-unresolved attribute"});if(h.Type!=null)unresolved.Add(h.Type);continue;}
    if(h.Type.Contains("_d__")||h.Type.StartsWith("UnityEngine.")||h.Type is "Rigidbody" or "Component" or "Transform" or "LocalizedString") {rows.Add(new{handler=h.Id,target=h.Target,status="manual-runtime/coroutine target"});continue;}
    if(!types.TryGetValue(h.Type.Split('.').Last(),out var candidates)){rows.Add(new{handler=h.Id,target=h.Target,status="manual-type absent"});continue;}
    var methods=candidates.SelectMany(c=>c.Type.Members.OfType<MethodDeclarationSyntax>().Where(x=>x.Identifier.Text==h.Method).Select(x=>(c.File,Method:x))).ToArray();
    // Overloads resolve by named parameters and exact simple type (including ref/out).
    bool MatchArgs(MethodDeclarationSyntax m)=>h.MethodNode.ParameterList.Parameters.Where(p=>!p.Identifier.Text.StartsWith("__")).All(p=>m.ParameterList.Parameters.Any(x=>x.Identifier.Text==ReviewedOrders.NativeArgument(h.Target,p.Identifier.Text,SimpleType(p.Type!.ToString()))&&SimpleType(x.Type!.ToString())==SimpleType(p.Type!.ToString())));
    var match=methods.Where(x=>(h.Overload==null||x.Method.ParameterList.Parameters.Select(p=>SimpleType(p.Type!.ToString())).SequenceEqual(h.Overload.Select(SimpleType)))&&MatchArgs(x.Method)).ToArray();
    if(match.Length!=1){rows.Add(new{handler=h.Id,target=h.Target,status=methods.Length==0?"manual-method absent":"manual-ambiguous or mismatched signature",candidateCount=methods.Length});unresolved.Add(h.Target);continue;}
    var key=(match[0].File,match[0].Method.SpanStart);if(!groups.TryGetValue(key,out var list))groups[key]=list=new();list.Add(h);targetMethods[key]=match[0].Method;
}
var outputByFile=new Dictionary<string,List<(MethodDeclarationSyntax Native,string Generated)>>();int generatedHandlers=0;
foreach(var group in groups){
    var native=targetMethods[group.Key];var hs=group.Value;var target=hs[0].Target;string? why=null;
    bool reviewed=ReviewedOrders.Groups.TryGetValue(target,out var reviewedOrder)
        && reviewedOrder.Length==hs.Count && reviewedOrder.ToHashSet().SetEquals(hs.Select(h=>h.Id));
    if(reviewed)hs=hs.OrderBy(h=>Array.IndexOf(reviewedOrder!,h.Id)).ToList();
    bool NeedsExposure(Handler h)=>!h.MethodNode.Modifiers.Any(SyntaxKind.PublicKeyword)&&!h.MethodNode.Modifiers.Any(SyntaxKind.InternalKeyword);
    bool CanExpose(Handler h)=>h.MethodNode.Modifiers.Any(SyntaxKind.PrivateKeyword)&&h.MethodNode.Modifiers.Any(SyntaxKind.StaticKeyword)
        && h.MethodNode.ParameterList.Parameters.All(p=>p.Type is PredefinedTypeSyntax || p.Type is NullableTypeSyntax nullable&&nullable.ElementType is PredefinedTypeSyntax || p.Identifier.Text!="__state");

    if(unresolved.Contains(target))why="other overload/handler unresolved";
    if(hs.Any(h=>h.Kind=="HarmonyTranspiler"))why="transpiler requires manual IL/source change";
    if(hs.Any(h=>h.Class.AncestorsAndSelf().OfType<TypeDeclarationSyntax>().Any(t=>t.Modifiers.Any(SyntaxKind.PrivateKeyword))||NeedsExposure(h)&&(!exposePrivate||!CanExpose(h))))why="patch access needs explicit exposure";
    if(native.Body==null&&native.ExpressionBody==null||native.TypeParameterList!=null||native.Modifiers.Any(SyntaxKind.AsyncKeyword)||native.ReturnType is RefTypeSyntax||native.ParameterList.Parameters.Any(p=>p.Modifiers.Any(SyntaxKind.OutKeyword)))why="special native signature/body";
    if(!reviewed&&hs.GroupBy(h=>h.Kind).Any(x=>x.Count()>1))why="multiple same-kind hooks require order review";
    if(!reviewed&&hs.Any(h=>h.MethodNode.AttributeLists.SelectMany(l=>l.Attributes).Any(a=>a.Name.ToString() is "HarmonyPriority" or "HarmonyBefore" or "HarmonyAfter")))why="explicit Harmony order requires review";
    if(!reviewed&&hs.Any(h=>h.Class.AttributeLists.SelectMany(l=>l.Attributes).Any(a=>a.Name.ToString() is "HarmonyPriority" or "HarmonyBefore" or "HarmonyAfter")))why="explicit class hook order requires review";
    if(hs.Any(h=>h.Type=="MainMenu"&&h.Method is "Start" or "GoToMenu"))why="native Android main menu replaces PC lobby UI";
    if(hs.Any(h=>h.MethodNode.ParameterList.Parameters.Any(p=>p.Identifier.Text is "__args" or "__originalMethod" or "__runOriginal"||p.Identifier.Text.StartsWith("___"))))why="advanced Harmony parameter requires manual binding";
    var stateParams=hs.SelectMany(h=>h.MethodNode.ParameterList.Parameters.Where(p=>p.Identifier.Text=="__state").Select(p=>(h,p))).ToArray();
    var states=stateParams.GroupBy(x=>x.h.ClassName).ToArray();
    if(states.Any(g=>g.Select(x=>x.p.Type!.ToString()).Distinct().Count()!=1||!g.Any(x=>x.h.Kind=="HarmonyPrefix")))why="state pairing not proven";
    string State(Handler h)=>"__ob_state_"+Array.FindIndex(states,g=>g.Key==h.ClassName);
    bool returns=native.ReturnType.ToString()!="void";
    var prefixes=hs.Where(h=>h.Kind=="HarmonyPrefix").ToArray();
    var posts=hs.Where(h=>h.Kind=="HarmonyPostfix").ToArray();
    var finals=hs.Where(h=>h.Kind=="HarmonyFinalizer").ToArray();
    if(prefixes.Any(h=>h.MethodNode.ReturnType.ToString() is not("void" or "bool")))why="unsupported prefix return";
    if(posts.Any(h=>h.MethodNode.ReturnType.ToString()!="void"))why="non-void postfix requires explicit passthrough";
    if(finals.Any(h=>h.MethodNode.ReturnType.ToString()!="void"))why="exception-replacing finalizer requires manual review";
    string? Args(Handler h){
        var args=new List<string>();foreach(var p in h.MethodNode.ParameterList.Parameters){var n=p.Identifier.Text;string value;
            if(n=="__instance"){if(native.Modifiers.Any(SyntaxKind.StaticKeyword)||p.Modifiers.Count>0)return null;value="this";}
            else if(n=="__result"){if(!returns||SimpleType(p.Type!.ToString())!=SimpleType(native.ReturnType.ToString()))return null;value="__ob_result";}
            else if(n=="__state"){if(stateParams.Length==0)return null;value=State(h);}
            else if(n=="__exception"){if(h.Kind!="HarmonyFinalizer"||p.Modifiers.Count>0)return null;value="__ob_error";}
            else if(n.StartsWith("__")&&int.TryParse(n.AsSpan(2),out int i)){if(i<0||i>=native.ParameterList.Parameters.Count)return null;var np=native.ParameterList.Parameters[i];if(SimpleType(np.Type!.ToString())!=SimpleType(p.Type!.ToString()))return null;value=np.Identifier.Text;}
            else {var mapped=ReviewedOrders.NativeArgument(h.Target,n,SimpleType(p.Type!.ToString()));if(native.ParameterList.Parameters.Any(a=>a.Identifier.Text==mapped))value=mapped;else return null;}
            var mod=p.Modifiers.FirstOrDefault(x=>x.IsKind(SyntaxKind.RefKeyword)||x.IsKind(SyntaxKind.OutKeyword)||x.IsKind(SyntaxKind.InKeyword));args.Add((mod.RawKind==0?"":mod.Text+" ")+value);
        }return string.Join(", ",args);
    }
    if(hs.Any(h=>Args(h)==null))why="parameter binding not proven";
    if(why!=null){foreach(var h in hs)rows.Add(new{handler=h.Id,target,status="manual-"+why});continue;}
    string id="__ob_native_"+native.Identifier.Text+"_"+native.SpanStart;
    string nativeArgs=string.Join(", ",native.ParameterList.Parameters.Select(p=>{
        var mod=p.Modifiers.FirstOrDefault(x=>x.IsKind(SyntaxKind.RefKeyword)||x.IsKind(SyntaxKind.InKeyword));return (mod.RawKind==0?"":mod.Text+" ")+p.Identifier.Text;
    }));
    string nativeCall=id+"("+nativeArgs+")"; string Call(Handler h)=>"global::"+h.ClassName+"."+h.MethodNode.Identifier.Text+"("+Args(h)+")";
    var body="{\nif (!global::OmniBonk.Android.AndroidHookGate.Enabled) { "+(returns?"return "+nativeCall+";":nativeCall+"; return;")+" }\n";
    if(returns)body+=native.ReturnType+" __ob_result = default;\n";
    foreach(var state in states){var first=state.First();body+=StateType(first.p.Type!.ToString(),first.h.Class)+" "+State(first.h)+" = default;\n";}
    body+="bool __ob_run = true;\n";
    if(finals.Length>0)body+="System.Exception __ob_error = null;\ntry {\n";
    foreach(var prefix in prefixes){
        bool affects=prefix.MethodNode.ReturnType.ToString()=="bool"||prefix.MethodNode.ParameterList.Parameters.Any(p=>p.Modifiers.Any(SyntaxKind.RefKeyword)||p.Modifiers.Any(SyntaxKind.OutKeyword));
        // Harmony continues non-mutating void prefixes even after a skip.
        body+=(affects?"if (__ob_run) ":"")+(prefix.MethodNode.ReturnType.ToString()=="bool"?"__ob_run = ":"")+Call(prefix)+";\n";
    }
    body+="if (__ob_run) "+(returns?"__ob_result = ":"")+nativeCall+";\n";
    foreach(var post in posts)body+=Call(post)+";\n";
    if(finals.Length>0){
        body+="} catch(System.Exception __ob_caught) { __ob_error = __ob_caught; }\n";
        // Still clean remaining scopes even if one of the scope closers fails.
        foreach(var final in finals)body+="try { "+Call(final)+"; } catch(System.Exception __ob_final_error) { if (__ob_error == null) __ob_error = __ob_final_error; }\n";
        body+="if (__ob_error != null) System.Runtime.ExceptionServices.ExceptionDispatchInfo.Capture(__ob_error).Throw();\n";
    }
    if(returns)body+="return __ob_result;\n";body+="}";
    var wrapper=native.WithoutLeadingTrivia().WithoutTrailingTrivia().WithBody((BlockSyntax)SyntaxFactory.ParseStatement(body)).WithExpressionBody(null).WithSemicolonToken(default);
    var helperMods=native.Modifiers.Where(x=>x.IsKind(SyntaxKind.StaticKeyword)||x.IsKind(SyntaxKind.UnsafeKeyword)).Prepend(SyntaxFactory.Token(SyntaxKind.PrivateKeyword));
    // Remove default arguments and attributes on the private helper; originals remain on public signature.
    var helper=native.WithoutLeadingTrivia().WithoutTrailingTrivia().WithIdentifier(SyntaxFactory.Identifier(id)).WithModifiers(SyntaxFactory.TokenList(helperMods)).WithAttributeLists(default).WithParameterList(native.ParameterList.WithParameters(SyntaxFactory.SeparatedList(native.ParameterList.Parameters.Select(p=>p.WithDefault(null).WithAttributeLists(default).WithModifiers(SyntaxFactory.TokenList(p.Modifiers.Where(m=>!m.IsKind(SyntaxKind.ThisKeyword))))))));
    string generated=wrapper.NormalizeWhitespace().ToFullString()+"\n"+helper.NormalizeWhitespace().ToFullString();var parse=SyntaxFactory.ParseCompilationUnit("class Candidate { "+generated+" }");if(parse.ContainsDiagnostics&&parse.GetDiagnostics().Any(d=>d.Severity==DiagnosticSeverity.Error)){foreach(var h in hs)rows.Add(new{handler=h.Id,target,status="manual-generated syntax rejected"});continue;}
    if(!outputByFile.TryGetValue(group.Key.Item1,out var list))outputByFile[group.Key.Item1]=list=new();list.Add((native,generated));generatedHandlers+=hs.Count;
    foreach(var h in hs){
        if(NeedsExposure(h)){if(!exposedByFile.TryGetValue(h.File,out var methods))exposedByFile[h.File]=methods=new();methods.Add(h.MethodNode);}
        rows.Add(new{handler=h.Id,target,status="candidate-direct original-call wrapper",reviewedOrder=reviewed,exposedPrivate=NeedsExposure(h),source=Path.GetRelativePath(gameRoot,group.Key.Item1)});
    }
}
if(args.Length>=4){var output=Path.GetFullPath(args[3]);if(output.StartsWith(gameRoot+Path.DirectorySeparatorChar)||Directory.Exists(output)&&Directory.EnumerateFileSystemEntries(output).Any())throw new InvalidOperationException("Use a separate empty candidate output");Directory.CreateDirectory(output);foreach(var (file,list) in outputByFile){string source=File.ReadAllText(file);foreach(var entry in list.OrderByDescending(x=>x.Native.SpanStart))source=source.Remove(entry.Native.SpanStart,entry.Native.Span.Length).Insert(entry.Native.SpanStart,entry.Generated);var tree=CSharpSyntaxTree.ParseText(source);if(tree.GetDiagnostics().Any(d=>d.Severity==DiagnosticSeverity.Error))throw new InvalidOperationException("Syntax error in generated candidate "+file);var dest=Path.Combine(output,Path.GetRelativePath(gameRoot,file));Directory.CreateDirectory(Path.GetDirectoryName(dest)!);File.WriteAllText(dest,source);}}
if(exposePrivate){
    var output=Path.GetFullPath(args[4]);
    if(output.StartsWith(patchRoot+Path.DirectorySeparatorChar)||Directory.Exists(output)&&Directory.EnumerateFileSystemEntries(output).Any())throw new InvalidOperationException("Use separate empty exposed patch output");
    Directory.CreateDirectory(output);
    foreach(var file in Directory.EnumerateFiles(patchRoot,"*.cs",SearchOption.AllDirectories)){
        string source=File.ReadAllText(file);
        if(exposedByFile.TryGetValue(file,out var methodList)){
            foreach(var method in methodList.Distinct().OrderByDescending(m=>m.SpanStart)){
                var token=method.Modifiers.Single(m=>m.IsKind(SyntaxKind.PrivateKeyword));
                source=source.Remove(token.SpanStart,token.Span.Length).Insert(token.SpanStart,"internal");
            }
        }
        var dest=Path.Combine(output,Path.GetRelativePath(patchRoot,file));Directory.CreateDirectory(Path.GetDirectoryName(dest)!);File.WriteAllText(dest,source);
    }
}
var stats=new{handlerCount=handlers.Count,sourceCandidates=generatedHandlers,candidateMethods=outputByFile.Values.Sum(x=>x.Count),candidateFiles=outputByFile.Count,needsManualReview=handlers.Count-generatedHandlers};
File.WriteAllText(args[2],JsonSerializer.Serialize(new{stats,warning="Candidate wrappers only, no game compile, patch precedence/access/API compatibility not validated. Missing hook groups must be completed before enabling.",rows},new JsonSerializerOptions{WriteIndented=true}));Console.WriteLine(JsonSerializer.Serialize(stats));
record Handler(string File,TypeDeclarationSyntax Class,MethodDeclarationSyntax MethodNode,string ClassName,string Kind,string? Type,string? Method,string[]? Overload){public string Id=>ClassName+"."+MethodNode.Identifier.Text;public string Target=>Type+"."+Method;}
