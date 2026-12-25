using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;

// Apply only to the assembled private Unity source candidate. The original
// Harmony attributes are audit metadata, no longer runtime patch instructions.
// Collection expressions are lowered using their real C#12 target types.
internal static class NativeSyntaxPrep
{
    internal static void Run(string root,string dependencyDirectory)
    {
        var paths=Directory.GetFiles(root,"*.cs",SearchOption.AllDirectories);
        var trees=paths.Select(p=>CSharpSyntaxTree.ParseText(File.ReadAllText(p),new CSharpParseOptions(LanguageVersion.CSharp12),p)).ToArray();
        var refs=((string?)AppContext.GetData("TRUSTED_PLATFORM_ASSEMBLIES")??"")
            .Split(Path.PathSeparator,StringSplitOptions.RemoveEmptyEntries)
            .Concat(Directory.Exists(dependencyDirectory)?Directory.GetFiles(dependencyDirectory,"*.dll"):Array.Empty<string>())
            .GroupBy(Path.GetFileName,StringComparer.OrdinalIgnoreCase).Select(g=>MetadataReference.CreateFromFile(g.First())).ToArray();
        var compilation=CSharpCompilation.Create("OmniBonkPrivateSourceCheck",trees,refs,new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary));
        int collections=0,metadata=0;
        var unresolved=new List<string>();
        var outputs=new List<(string Path,string Source)>();
        foreach(var tree in trees)
        {
            var model=compilation.GetSemanticModel(tree,ignoreAccessibility:true);
            var syntax=tree.GetRoot();var edits=new List<(int Start,int Length,string Replacement)>();
            void Blank(SyntaxNode n)
            {
                string raw=tree.GetText().ToString(n.Span);
                edits.Add((n.SpanStart,n.Span.Length,new string(raw.Select(c=>c=='\r'||c=='\n'?c:' ').ToArray())));
                metadata++;
            }
            foreach(var attr in syntax.DescendantNodes().OfType<AttributeListSyntax>())
            {
                var harmony=attr.Attributes.Where(a=>a.Name.ToString().StartsWith("Harmony",StringComparison.Ordinal)).ToArray();
                if(harmony.Length==0)continue;
                if(harmony.Length!=attr.Attributes.Count){unresolved.Add(tree.FilePath+": mixed Harmony attribute list");continue;}
                Blank(attr);
            }
            foreach(var u in syntax.DescendantNodes().OfType<UsingDirectiveSyntax>().Where(u=>u.Name?.ToString()=="HarmonyLib"))Blank(u);
            foreach(var expr in syntax.DescendantNodes().OfType<CollectionExpressionSyntax>())
            {
                if(expr.Ancestors().OfType<AttributeListSyntax>().Any(a=>a.Attributes.All(at=>at.Name.ToString().StartsWith("Harmony"))))continue;
                if(expr.Elements.Any(e=>e is SpreadElementSyntax)){unresolved.Add(tree.FilePath+": unreviewed spread "+expr);continue;}
                string elements=string.Join(", ",expr.Elements.Select(e=>e.ToString()));
                ITypeSymbol? target=model.GetTypeInfo(expr).ConvertedType;
                string? replacement=null;
                if(target is IArrayTypeSymbol a)
                {
                    var item=a.ElementType.ToDisplayString(SymbolDisplayFormat.MinimallyQualifiedFormat);
                    replacement=expr.Elements.Count==0?$"System.Array.Empty<{item}>()":$"new {item}[] {{ {elements} }}";
                }
                else if(target is INamedTypeSymbol t&&t.TypeKind!=TypeKind.Error)
                {
                    if(t.Name is "List" or "Dictionary" or "HashSet" or "ConcurrentDictionary" or "ConcurrentQueue" or "ConcurrentBag" or "Queue" or "SortedDictionary" or "SortedSet")
                        replacement=expr.Elements.Count==0?"new()":"new() { "+elements+" }";
                    else if(t.IsGenericType&&t.TypeArguments.Length==1&&t.TypeKind==TypeKind.Interface)
                    {
                        var item=t.TypeArguments[0].ToDisplayString(SymbolDisplayFormat.MinimallyQualifiedFormat);
                        if(t.Name is "IEnumerable" or "IReadOnlyList" or "IReadOnlyCollection")
                            replacement=expr.Elements.Count==0?$"System.Array.Empty<{item}>()":$"new {item}[] {{ {elements} }}";
                        else if(t.Name is "IList" or "ICollection")
                            replacement=$"new System.Collections.Generic.List<{item}>() {{ {elements} }}";
                    }
                }
                // External Unity calls may have no symbols in this hosted
                // source-only semantic model; the reviewed nonempty direct array
                // arguments have homogeneous native element types.
                if(replacement==null&&expr.Elements.Count>0&&expr.Parent is ArgumentSyntax)
                    replacement="new[] { "+elements+" }";
                if(replacement==null&&expr.Elements.Count==0&&expr.Parent is EqualsValueClauseSyntax eq&&eq.Parent is VariableDeclaratorSyntax v&&v.Parent is VariableDeclarationSyntax d)
                {
                    var declared=d.Type.ToString();
                    if(declared.EndsWith("[]"))replacement="System.Array.Empty<"+declared[..^2]+">()";
                    else if(new[]{"List<","Dictionary<","HashSet<","ConcurrentDictionary<","ConcurrentQueue<","ConcurrentBag<","Queue<"}.Any(n=>declared.Contains(n)))replacement="new()";
                }
                if(replacement==null)
                {
                    unresolved.Add(Path.GetFileName(tree.FilePath)+":"+(expr.GetLocation().GetLineSpan().StartLinePosition.Line+1)+" "+expr+" target="+target+" parent="+expr.Parent?.ToString());
                    continue;
                }
                edits.Add((expr.SpanStart,expr.Span.Length,replacement));collections++;
            }
            string source=tree.GetText().ToString();
            foreach(var edit in edits.OrderByDescending(e=>e.Start))source=source.Remove(edit.Start,edit.Length).Insert(edit.Start,edit.Replacement);
            outputs.Add((tree.FilePath,source));
        }
        foreach(var issue in unresolved)Console.WriteLine("UNRESOLVED NATIVE SYNTAX: "+issue);
        if(unresolved.Count!=0)throw new InvalidOperationException(unresolved.Count+" unsupported native syntax sites");
        int errors=0;
        foreach(var file in outputs)
        {
            var tree=CSharpSyntaxTree.ParseText(file.Source,new CSharpParseOptions(LanguageVersion.CSharp9),file.Path);
            var native=tree.GetRoot();
            if(native.DescendantNodes().OfType<CollectionExpressionSyntax>().Any()||native.DescendantNodes().OfType<TypeDeclarationSyntax>().Any(t=>t.ParameterList!=null))
            { Console.WriteLine("UNRESOLVED C#9 construct: "+file.Path);errors++; }
            foreach(var diagnostic in tree.GetDiagnostics().Where(d=>d.Severity==DiagnosticSeverity.Error&&d.Id!="CS1029"))
            {Console.WriteLine("NATIVE PARSE: "+diagnostic);errors++;}
        }
        if(errors>0)throw new InvalidOperationException(errors+" native source syntax errors");
        foreach(var file in outputs)File.WriteAllText(file.Path,file.Source);
        Console.WriteLine($"Lowered {collections} collection expressions and removed {metadata} desktop Harmony declarations in {outputs.Count} private C# sources. Syntax only; Unity type checking still required.");
    }
}
