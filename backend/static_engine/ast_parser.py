"""Two real syntax-tree frontends emitting a shared declaration model."""
import hashlib
import re
import javalang
from tree_sitter import Language, Parser
import tree_sitter_java

CLASS_NODES = (javalang.tree.ClassDeclaration, javalang.tree.InterfaceDeclaration,
               javalang.tree.EnumDeclaration, javalang.tree.AnnotationDeclaration)
METHOD_NODES = (javalang.tree.MethodDeclaration, javalang.tree.ConstructorDeclaration)

def stable(*parts):
    return hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:24]

def java_type(node):
    if node is None: return "void"
    name = node.name
    arguments = getattr(node, "arguments", None)
    if arguments:
        name += "<" + ",".join(java_type(a.type) if a.type else "?" for a in arguments) + ">"
    child = getattr(node, "sub_type", None)
    if child: name += "." + java_type(child)
    return name + "[]" * len(getattr(node, "dimensions", None) or [])

def declaration(category, name, container, file, line, parser, **values):
    identity = values.get("signature", name)
    return dict(id=stable(file, category, container, identity, line), name=name,
                source=file,line=line,provenance=parser,**values)

def primary(source, file):
    tree = javalang.parse.parse(source)
    package = tree.package.name if tree.package else ""
    imports = [i.path + (".*" if i.wildcard else "") for i in tree.imports]
    classes, methods, literals = [], [], []
    anonymous={id(n):"$anonymous"+str(i) for i,(_,n) in enumerate(
        ((p,n) for p,n in tree if isinstance(n,javalang.tree.ClassCreator) and n.body),1)}
    def method_nodes(method):
        return [(p,n) for p,n in method if not any(isinstance(x,CLASS_NODES) or (isinstance(x,javalang.tree.ClassCreator) and x.body) for x in p)]
    for path, node in tree:
        owners = [n.name if isinstance(n,CLASS_NODES) else anonymous[id(n)] for n in path if isinstance(n,CLASS_NODES) or id(n) in anonymous]
        owner = ".".join([package] + owners).strip(".")
        line = node.position.line if node.position else None
        if isinstance(node, CLASS_NODES) or id(node) in anonymous:
            local_name=anonymous.get(id(node),getattr(node,"name",""))
            name = ".".join([owner,local_name]).strip(".")
            extends = node.type if id(node) in anonymous else getattr(node,"extends",None)
            extends = extends if isinstance(extends,list) else [extends] if extends else []
            interfaces = getattr(node,"implements",None) or []
            fields = [dict(name=d.name,type=java_type(f.type),line=f.position.line if f.position else None)
                      for f in (getattr(node,"fields",[]) if id(node) not in anonymous else [f for f in node.body if isinstance(f,javalang.tree.FieldDeclaration)]) for d in f.declarators]
            classes.append(declaration("class",name,owner,file,line,"javalang",kind="anonymous" if id(node) in anonymous else type(node).__name__.replace("Declaration","").lower(),
                package=package,imports=imports,superclasses=[] if id(node) in anonymous else [java_type(t) for t in extends],
                interfaces=[java_type(t) for t in interfaces],parents=[java_type(t) for t in extends+interfaces],
                annotations=[a.name for a in getattr(node,"annotations",[])],modifiers=sorted(getattr(node,"modifiers",[])),
                fields=[f["name"] for f in fields],field_declarations=fields,extraction_complete=True))
        if isinstance(node, METHOD_NODES):
            params = [dict(name=p.name,type=java_type(p.type)+("..." if p.varargs else "")) for p in node.parameters]
            calls = [dict(name=n.member,qualifier=n.qualifier or "",line=n.position.line if n.position else line,
                     boolean_arguments=[a.value for a in n.arguments if isinstance(a,javalang.tree.Literal) and a.value in ("true","false")])
                     for _,n in method_nodes(node) if isinstance(n,javalang.tree.MethodInvocation)]
            local_types = {d.name:java_type(n.type) for _,n in method_nodes(node) if isinstance(n,javalang.tree.LocalVariableDeclaration) for d in n.declarators}
            body = getattr(node,"body",None)
            methods.append(declaration("method",node.name,owner,file,line,"javalang",owner=owner,
                signature=node.name+"("+",".join(p["type"] or "?" for p in params)+")",
                kind="constructor" if isinstance(node,javalang.tree.ConstructorDeclaration) else "method",
                parameters=[p["type"] for p in params],parameter_declarations=params,
                return_type=None if isinstance(node,javalang.tree.ConstructorDeclaration) else java_type(node.return_type),
                modifiers=sorted(node.modifiers),annotations=[a.name for a in node.annotations],invocations=calls,
                body_present=body is not None,body_empty=body==[],
                unconditional_true=bool(body and len(body)==1 and isinstance(body[0],javalang.tree.ReturnStatement) and isinstance(body[0].expression,javalang.tree.Literal) and body[0].expression.value=="true"),
                body_reconstruction="stub" if any(isinstance(n,javalang.tree.Literal) and n.value.startswith('"Method not decompiled:') for _,n in method_nodes(node)) else "available",
                returns_true=any(isinstance(n,javalang.tree.ReturnStatement) and isinstance(n.expression,javalang.tree.Literal) and n.expression.value=="true" for _,n in method_nodes(node)),
                local_types=local_types,extraction_complete=True))
        if isinstance(node,javalang.tree.VariableDeclarator) and isinstance(node.initializer,javalang.tree.Literal):
            value = node.initializer.value
            if value.startswith('"'):
                parent = next((n for n in reversed(path) if getattr(n,"position",None)),None)
                literals.append((owner,node.name,value[1:-1],parent.position.line if parent else line))
    return classes, methods, literals, True

def secondary(source, file):
    data = source.encode("utf-8")
    tree = Parser(Language(tree_sitter_java.language())).parse(data)
    def text(n):
        return data[n.start_byte:n.end_byte].decode("utf-8",errors="replace") if n else ""
    def descendants(node):
        stack = list(reversed(node.named_children))
        while stack:
            n=stack.pop()
            yield n
            stack.extend(reversed(n.named_children))
    root = tree.root_node
    package_node = next((n for n in root.named_children if n.type=="package_declaration"),None)
    package = next((text(n) for n in package_node.named_children if n.type in {"identifier","scoped_identifier"}),"") if package_node else ""
    imports = [text(n).removeprefix("import ").removeprefix("static ").rstrip(";").strip()
               for n in root.named_children if n.type=="import_declaration"]
    classes,methods,literals = [],[],[]
    def modifiers(node):
        m=next((c for c in node.named_children if c.type=="modifiers"),None)
        annotations=[text(c.child_by_field_name("name")) for c in m.named_children if c.type in {"annotation","marker_annotation"}] if m else []
        keywords=[text(c) for c in m.children if not c.is_named] if m else []
        return annotations,sorted(keywords)
    anonymous_count=0
    def visit(node,owner):
        nonlocal anonymous_count
        name=text(node.child_by_field_name("name"))
        line=node.start_point.row+1
        annotations,mods=modifiers(node)
        anonymous_body=next((n for n in node.named_children if n.type=="class_body"),None) if node.type=="object_creation_expression" else None
        if node.type in {"class_declaration","interface_declaration","enum_declaration","record_declaration","annotation_type_declaration"} or anonymous_body:
            if anonymous_body:
                anonymous_count+=1
                name="$anonymous"+str(anonymous_count)
            qualified=".".join([owner,name]).strip(".")
            supers=node.child_by_field_name("superclass")
            interfaces=node.child_by_field_name("interfaces")
            if node.type=="interface_declaration":
                supers=next((n for n in node.named_children if n.type=="extends_interfaces"),None)
            def types(n):
                if not n:return []
                group=next((x for x in n.named_children if x.type=="type_list"),n)
                return [text(c) for c in group.named_children]
            body=anonymous_body or node.child_by_field_name("body")
            fields=[]
            for field in body.named_children if body else []:
                if field.type not in {"field_declaration","constant_declaration"}:continue
                t=text(field.child_by_field_name("type"))
                fields.extend(dict(name=text(d.child_by_field_name("name")),type=t,line=field.start_point.row+1)
                              for d in field.named_children if d.type=="variable_declarator" and d.child_by_field_name("name"))
            classes.append(declaration("class",qualified,owner,file,line,"tree-sitter",
                kind="anonymous" if anonymous_body else node.type.removesuffix("_declaration"),package=package,imports=imports,
                superclasses=types(supers),interfaces=types(interfaces),parents=[text(node.child_by_field_name("type"))] if anonymous_body else types(supers)+types(interfaces),
                annotations=annotations,modifiers=mods,fields=[f["name"] for f in fields],field_declarations=fields,
                extraction_complete=not node.has_error))
            owner=qualified
        if node.type in {"method_declaration","constructor_declaration","compact_constructor_declaration"}:
            params_node=node.child_by_field_name("parameters")
            params=[]
            for p in params_node.named_children if params_node else []:
                if p.type not in {"formal_parameter","spread_parameter"}:continue
                t=p.child_by_field_name("type")
                if not t:t=next((c for c in p.named_children if c.type not in {"modifiers","variable_declarator","identifier"}),None)
                pname=p.child_by_field_name("name")
                if not pname:
                    d=next((c for c in p.named_children if c.type=="variable_declarator"),None)
                    pname=d.child_by_field_name("name") if d else None
                params.append(dict(name=text(pname),type=text(t)+("..." if p.type=="spread_parameter" else "")+text(p.child_by_field_name("dimensions"))))
            body=node.child_by_field_name("body")
            nodes=[]
            if body:
                stack=list(reversed(body.named_children))
                while stack:
                    n=stack.pop()
                    if n.type in {"class_body","class_declaration","interface_declaration"}:continue
                    nodes.append(n)
                    stack.extend(reversed(n.named_children))
            calls=[dict(name=text(n.child_by_field_name("name")),qualifier=text(n.child_by_field_name("object")),
                line=n.start_point.row+1,boolean_arguments=[text(a) for a in n.child_by_field_name("arguments").named_children if a.type in {"true","false"}])
                for n in nodes if n.type=="method_invocation"]
            local_types={text(d.child_by_field_name("name")):text(n.child_by_field_name("type"))
                for n in nodes if n.type=="local_variable_declaration" for d in n.named_children if d.type=="variable_declarator"}
            methods.append(declaration("method",name,owner,file,line,"tree-sitter",owner=owner,
                signature=name+"("+",".join(p["type"] or "?" for p in params)+")",
                kind="method" if node.type=="method_declaration" else "constructor",
                parameters=[p["type"] for p in params],parameter_declarations=params,
                return_type=text(node.child_by_field_name("type")) if node.type=="method_declaration" else None,
                modifiers=mods,annotations=annotations,invocations=calls,local_types=local_types,
                body_present=body is not None,body_empty=body is not None and not body.named_children,
                unconditional_true=bool(body and len(body.named_children)==1 and body.named_children[0].type=="return_statement" and any(c.type=="true" for c in body.named_children[0].named_children)),
                body_reconstruction="stub" if any(n.type=="string_literal" and text(n).startswith('"Method not decompiled:') for n in nodes) else "available",
                returns_true=any(n.type=="return_statement" and any(c.type=="true" for c in n.named_children) for n in nodes),
                extraction_complete=not node.has_error))
        if node.type=="variable_declarator":
            value=node.child_by_field_name("value")
            if value and value.type in {"string_literal","string_template"}:
                literals.append((owner,name,text(value)[1:-1],line))
        for child in node.named_children:
            visit(child,owner)
    visit(root,package)
    return classes,methods,literals,not root.has_error

def parse_source(source,file,parser=None):
    provenance="javalang"
    try:
        if parser=="tree-sitter": raise javalang.parser.JavaSyntaxError()
        classes,methods,literals,complete=primary(source,file)
    except (javalang.parser.JavaSyntaxError,javalang.tokenizer.LexerError,TypeError,RecursionError):
        classes,methods,literals,complete=secondary(source,file)
        provenance="tree-sitter"
    # Error recovery can produce unnameable declarations. Keep their source marked
    # incomplete while exporting only records with a defensible source identity.
    for c in classes:
        fields=c["field_declarations"]
        retained=[f for f in fields if f["name"]]
        if len(retained)!=len(fields):
            complete=False
            c["extraction_complete"]=False
        for field in retained:
            if not field["type"]:
                field["type"]=None
                c["extraction_complete"]=False
                complete=False
        c["field_declarations"]=retained
        c["fields"]=[f["name"] for f in retained]
        for key in ("parents","interfaces","superclasses"):
            if any(not value for value in c[key]):
                complete=False
                c["extraction_complete"]=False
                c[key]=[value for value in c[key] if value]
    retained_methods=[]
    for method in methods:
        if not method["name"]:
            complete=False
            continue
        if any(not t for t in method["parameters"]):
            method["parameters"]=[t or None for t in method["parameters"]]
            method["extraction_complete"]=False
            complete=False
        candidates=[c for c in classes if c["name"]==method["owner"] and (c["line"] or 0)<=(method["line"] or 0)]
        if not candidates:
            complete=False
            continue
        method["class_id"]=max(candidates,key=lambda c:c["line"] or 0)["id"]
        retained_methods.append(method)
    methods=retained_methods
    from .detectors import detect
    indicators,evidence=detect(classes,methods,literals,file,complete)
    return classes,methods,indicators,evidence,provenance,complete
