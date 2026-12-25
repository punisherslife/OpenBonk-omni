using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using System.Text.Json;

// Desktop IL2CPP reference proxies publicize many native members. In the
// native build both game and mod share Assembly-CSharp. Widen only an exact
// native source member that Roslyn identifies as inaccessible from mod code.
// Do not modify virtual signatures, readonly flags, or unresolved symbols.
internal static class NativeAccessPrep
{
    internal static void Run(string root,string dependencyDirectory,string report)
    {
        root=Path.GetFullPath(root);
        string mod=Path.Combine(root,"OmniBonkAndroid")+Path.DirectorySeparatorChar;
        if(!Directory.Exists(mod))throw new InvalidOperationException("Run only on staged private overlay");
        var paths=Directory.GetFiles(root,"*.cs",SearchOption.AllDirectories);
        var trees=paths.Select(p=>CSharpSyntaxTree.ParseText(File.ReadAllText(p),new CSharpParseOptions(LanguageVersion.CSharp9,preprocessorSymbols:new[]{"UNITY_ANDROID"}),p)).ToArray();
        var refs=((string?)AppContext.GetData("TRUSTED_PLATFORM_ASSEMBLIES")??"")
            .Split(Path.PathSeparator,StringSplitOptions.RemoveEmptyEntries)
            .Concat(Directory.Exists(dependencyDirectory)?Directory.GetFiles(dependencyDirectory,"*.dll"):Array.Empty<string>())
            .GroupBy(Path.GetFileName,StringComparer.OrdinalIgnoreCase).Select(g=>MetadataReference.CreateFromFile(g.First())).ToArray();
        var compilation=CSharpCompilation.Create("OmniBonkNativeAccessReview",trees,refs,new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary));
        var edits=new Dictionary<(string File,int Position),(int Length,string Text,string Symbol)>();
        var unresolved=new HashSet<string>();
        bool IsNative(SyntaxNode n)=>n.SyntaxTree.FilePath.StartsWith(root+Path.DirectorySeparatorChar)&&!n.SyntaxTree.FilePath.StartsWith(mod);
        void AddEdit(SyntaxNode declaration,SyntaxTokenList modifiers,int fallbackPosition,string label,bool accessor=false,Accessibility owner=Accessibility.NotApplicable)
        {
            if(!IsNative(declaration))return;
            var token=modifiers.FirstOrDefault(t=>t.IsKind(SyntaxKind.PrivateKeyword)||t.IsKind(SyntaxKind.ProtectedKeyword));
            if(token.RawKind!=0)
            {
                string replacement=token.IsKind(SyntaxKind.ProtectedKeyword)?"protected internal":"internal";
                if(accessor&&owner==Accessibility.Internal)replacement="";
                if(modifiers.Count(t=>t.IsKind(SyntaxKind.PrivateKeyword)||t.IsKind(SyntaxKind.ProtectedKeyword)||t.IsKind(SyntaxKind.InternalKeyword)||t.IsKind(SyntaxKind.PublicKeyword))!=1)
                {unresolved.Add(label+" (combined accessibility)");return;}
                edits.TryAdd((declaration.SyntaxTree.FilePath,token.SpanStart),(token.Span.Length,replacement,label));
                return;
            }
            if(modifiers.Any(t=>t.IsKind(SyntaxKind.PublicKeyword)||t.IsKind(SyntaxKind.InternalKeyword)))return;
            var position=modifiers.Count>0?modifiers[0].SpanStart:fallbackPosition;
            edits.TryAdd((declaration.SyntaxTree.FilePath,position),(0,"internal ",label));
        }
        void Expose(ISymbol symbol)
        {
            symbol=symbol.OriginalDefinition;
            if(symbol.DeclaredAccessibility is not (Accessibility.Private or Accessibility.Protected))return;
            string label=symbol.ToDisplayString(SymbolDisplayFormat.CSharpErrorMessageFormat);
            var locations=symbol.DeclaringSyntaxReferences.Where(x=>!x.SyntaxTree.FilePath.StartsWith(mod)).ToArray();
            if(locations.Length!=1)return;
            var decl=locations[0].GetSyntax();
            if(!IsNative(decl))return;
            if(symbol is IMethodSymbol method)
            {
                if(method.IsVirtual||method.IsOverride||method.IsAbstract||method.MethodKind!=MethodKind.Ordinary)
                {unresolved.Add(label+" (virtual or special method; review)");return;}
                if(decl is MethodDeclarationSyntax m)AddEdit(m,m.Modifiers,m.ReturnType.SpanStart,label);
                return;
            }
            if(symbol is IFieldSymbol field&&decl is VariableDeclaratorSyntax v&&v.Parent?.Parent is FieldDeclarationSyntax f)
            {AddEdit(f,f.Modifiers,f.Declaration.SpanStart,label);return;}
            if(symbol is IPropertySymbol prop&&decl is PropertyDeclarationSyntax p)
            {
                if(prop.IsVirtual||prop.IsOverride||prop.IsAbstract){unresolved.Add(label+" (virtual property; review)");return;}
                AddEdit(p,p.Modifiers,p.Type.SpanStart,label);return;
            }
            if(symbol is INamedTypeSymbol nt&&nt.ContainingType!=null&&decl is TypeDeclarationSyntax td)
            {
                if(td.AttributeLists.SelectMany(l=>l.Attributes).Any(at=>at.Name.ToString().Contains("CompilerGenerated"))){unresolved.Add(label+" (generated type; review)");return;}
                AddEdit(td,td.Modifiers,td.Keyword.SpanStart,label);
            }
        }
        foreach(var tree in trees.Where(t=>t.FilePath.StartsWith(mod)))
        {
            var model=compilation.GetSemanticModel(tree);
            var syntax=tree.GetRoot();
            foreach(var member in syntax.DescendantNodes().OfType<MemberAccessExpressionSyntax>())
            {
                var info=model.GetSymbolInfo(member);
                if(info.CandidateReason==CandidateReason.Inaccessible&&info.CandidateSymbols.Length==1)Expose(info.CandidateSymbols[0]);
            }
            foreach(var assign in syntax.DescendantNodes().OfType<AssignmentExpressionSyntax>())
            {
                var symbol=model.GetSymbolInfo(assign.Left).Symbol;
                if(symbol is IFieldSymbol field&&field.IsReadOnly&&field.DeclaringSyntaxReferences.Any(r=>!r.SyntaxTree.FilePath.StartsWith(mod)))
                    unresolved.Add(field.ToDisplayString()+" (readonly assignment; review)");
                if(symbol is IPropertySymbol prop&&prop.SetMethod is{DeclaredAccessibility:Accessibility.Private or Accessibility.Protected} setter)
                {
                    if(prop.IsVirtual||prop.IsOverride||prop.IsAbstract){unresolved.Add(prop.ToDisplayString()+" (virtual setter; review)");continue;}
                    var refs2=setter.DeclaringSyntaxReferences.ToArray();
                    if(refs2.Length==1&&refs2[0].GetSyntax() is AccessorDeclarationSyntax a&&IsNative(a))
                        AddEdit(a,a.Modifiers,a.Keyword.SpanStart,prop.ToDisplayString()+" setter",true,prop.DeclaredAccessibility);
                }
            }
        }
        foreach(var group in edits.GroupBy(e=>e.Key.File))
        {
            string source=File.ReadAllText(group.Key);
            foreach(var e in group.OrderByDescending(e=>e.Key.Position))source=source.Remove(e.Key.Position,e.Value.Length).Insert(e.Key.Position,e.Value.Text);
            var parsed=CSharpSyntaxTree.ParseText(source,new CSharpParseOptions(LanguageVersion.CSharp9));
            if(parsed.GetDiagnostics().Any(d=>d.Severity==DiagnosticSeverity.Error&&d.Id!="CS1029"))throw new InvalidOperationException("Access promotion failed source syntax: "+group.Key);
            File.WriteAllText(group.Key,source);
        }
        var result=new{widened=edits.Count,files=edits.Select(e=>e.Key.File).Distinct().Count(),members=edits.Select(e=>new{file=Path.GetRelativePath(root,e.Key.File),symbol=e.Value.Symbol}),unresolved=unresolved.OrderBy(s=>s),warning="Semantic source-only pass without Unity engine references. The real Unity compiler still must review all unresolved and native APIs."};
        File.WriteAllText(report,JsonSerializer.Serialize(result,new JsonSerializerOptions{WriteIndented=true}));
        Console.WriteLine($"Widened {result.widened} proven native source access sites in {result.files} files. {unresolved.Count} special known cases remain; not Unity type verification.");
    }
}
