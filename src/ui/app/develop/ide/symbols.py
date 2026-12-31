import re
import ast
CONTAINER=re.compile(r"\b(?:class|struct|enum|trait|impl|interface|namespace|record|union)\s+([\w.:]+)")
FUNCTION=re.compile(r"\b(?:async\s+def|def|function|fn|sub)\s+([\w.:]+)|(?:[\w:*&<>\[\]]+\s+)*(\w+)\s*\([^;]*\)\s*(?:\{|;|$)")
FIELD=re.compile(r"^(?:(?:pub|public|private|protected|static|const|mut)\s+)*(?:[\w:*&<>\[\]]+\s+)+(\w+)\s*(?:\[[^\]]*\])?\s*(?:[;=]|,|$)|^(\w+)\s*:\s*[^;]+")
SKIP={"if","for","while","switch","catch","return","else","match","with"}
def typed_outline(lines,language):
    if language not in {"C","C++","Python","Java","JavaScript","Lua","Rust","Zig","PHP","Perl"}:
        return []
    if language=="Python":
        try:
            root=ast.parse("\n".join(lines[:50000]))
        except SyntaxError:
            pass
        else:
            result=[]
            seen=set()
            def add(name,node,parent,kind):
                key=parent,name,kind
                if key in seen:return None
                seen.add(key)
                index=len(result)
                result.append((name,node.lineno-1,parent,kind))
                return index
            def walk(node,parent=None):
                if len(result)>=1000:return
                if isinstance(node,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
                    kind="class" if isinstance(node,ast.ClassDef) else (
                        "method" if parent is not None and result[parent][3]=="class" else "function")
                    index=add(node.name,node,parent,kind)
                    if index is None:return
                    for child in node.body:walk(child,index)
                    return
                if isinstance(node,(ast.Assign,ast.AnnAssign,ast.NamedExpr)):
                    targets=node.targets if isinstance(node,ast.Assign) else [node.target]
                    for target in targets:
                        for item in ast.walk(target):
                            if isinstance(item,ast.Name) and isinstance(item.ctx,ast.Store):
                                add(item.id,node,parent,"variable")
                            elif isinstance(item,ast.Attribute) and isinstance(item.ctx,ast.Store):
                                add(item.attr,node,parent,"variable")
                for child in ast.iter_child_nodes(node):walk(child,parent)
            walk(root)
            return result
    result=[]
    seen={}
    parents=[]
    depth=0
    in_comment=False
    pending=None
    indentation=language=="Python"
    for row,text in enumerate(lines):
        if row>=50000 or len(result)>=1000:
            break
        text=text[:2000]
        if not text.strip():
            continue
        indent=len(text.expandtabs(4))-len(text.expandtabs(4).lstrip())
        clean=text
        if in_comment:
            end=clean.find("*/")
            if end<0:
                continue
            clean=clean[end+2:]
            in_comment=False
        clean=re.sub(r'"(?:\\.|[^"\\])*"', '""',clean)
        clean=re.sub(r"'(?:\\.|[^'\\])*'", "''",clean)
        clean=re.sub(r"//.*|#.*" if language not in {"Markdown","reStructuredText"} else r"//.*","",clean)
        if "/*" in clean:
            first,remain=clean.split("/*",1)
            if "*/" in remain:
                clean=first+remain.split("*/",1)[1]
            else:
                clean=first
                in_comment=True
        clean=clean.strip()
        if not clean:
            continue
        if indentation:
            while parents and indent<=parents[-1][1]:
                parents.pop()
        else:
            leading=len(clean)-len(clean.lstrip("}"))
            while parents and depth-leading<parents[-1][1]:
                parents.pop()
            if pending is not None:
                if clean.startswith("{"):
                    node,kind=pending
                    parents.append((node,depth+1,kind))
                pending=None
        container=CONTAINER.search(clean)
        func=FUNCTION.match(clean)
        field=FIELD.match(clean)
        variable=re.match(r"^(?:(?:let|var|const|local|my|our|static|mut)\s+)*(?:[$@%])?([A-Za-z_]\w*)\s*(?::[^=]+)?=(?!=)",clean)
        name=kind=None
        if container and not clean.startswith(("return ","new ")):
            name,kind=container.group(1).rstrip(":"),"container"
        elif func and (func.group(1) or re.match(r"^(?:[\w:*&<>\[\]]+\s+)+\w+\s*\(",clean) or (parents and parents[-1][2]=="container" and clean.endswith("{"))):
            name=func.group(1) or func.group(2)
            kind="function"
            if name in SKIP:
                name=None
        elif variable:
            name,kind=variable.group(1),"field"
        elif field:
            name=field.group(1) or field.group(2)
            kind="field"
        elif language=="Markdown" and re.match(r"^#{1,6}\s",clean):
            name,kind=clean,"heading"
        if name and clean.split(None,1)[0].rstrip(":") not in SKIP:
            parent=parents[-1][0] if parents else None
            symbol_kind={"container":"class","field":"variable"}.get(kind,kind)
            if kind=="function" and parent is not None and result[parent][3]=="class":
                symbol_kind="method"
            scope=(parent,name,symbol_kind)
            if scope in seen:
                index=seen[scope]
            else:
                index=len(result)
                seen[scope]=index
                result.append((name,row,parent,symbol_kind))
            if kind in ("container","function"):
                if indentation and clean.endswith(":"):
                    parents.append((index,indent,kind))
                elif not indentation and "{" in clean and clean.count("{")>clean.count("}"):
                    parents.append((index,depth+1,kind))
                elif not indentation and "{" not in clean and not clean.endswith(";"):
                    pending=(index,kind)
        depth=max(0,depth+clean.count("{")-clean.count("}"))
        if not indentation:
            while parents and depth<parents[-1][1]:
                parents.pop()
    return result
def outline(lines,language):
    return [(name,row,parent) for name,row,parent,kind in typed_outline(lines,language)]
