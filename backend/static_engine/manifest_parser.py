"""Decoded XML plus bounded safe Apktool metadata with per-field provenance."""
from pathlib import Path
import yaml
from defusedxml import ElementTree as ET
A = "{http://schemas.android.com/apk/res/android}"

class MetadataLoader(yaml.BaseLoader):
    """Only strings, sequences and mappings, with duplicate keys rejected."""
    def construct_mapping(self,node,deep=False):
        keys=[self.construct_object(k,deep=deep) for k,_ in node.value]
        if len(set(keys))!=len(keys):
            raise ValueError("Duplicate metadata key")
        return super().construct_mapping(node,deep=deep)


def parse_manifest(path):
    path = Path(path)
    root = ET.parse(path).getroot()
    if root.tag != "manifest":
        raise ValueError("Expected manifest root")
    def attrs(element):
        # Only Android attributes receive their standard local names.
        return {k[len(A):] if k.startswith(A) else k: v for k, v in element.attrib.items()}
    raw = attrs(root)
    warnings = []
    provenance = {}
    yml = {}
    metadata = path.with_name("apktool.yml")
    if metadata.exists():
        try:
            if metadata.stat().st_size > 1024 * 1024:
                raise ValueError("Metadata too large")
            yml = yaml.load(metadata.read_text(encoding="utf-8"),Loader=MetadataLoader) or {}
            if not isinstance(yml, dict):
                raise ValueError("Expected mapping")
        except (ValueError, TypeError, RecursionError, yaml.YAMLError):
            warnings.append("Malformed apktool.yml metadata")
            yml = {}
    sdk_node = root.find("uses-sdk")
    xml_sdk = attrs(sdk_node) if sdk_node is not None else {}
    def resolve(key, section, integer=False):
        xml = xml_sdk.get(key) if section == "sdkInfo" else raw.get(key)
        group = yml.get(section, {})
        other = group.get(key) if isinstance(group, dict) else None
        def normalize(value):
            if value is None: return None
            if isinstance(value, (dict, list, bool)): return None
            if integer:
                try:
                    n = int(str(value), 0) if str(value).startswith("0x") else int(str(value))
                    return n if n >= (1 if section=="sdkInfo" else 0) else None
                except ValueError: return None
            return str(value)
        left, right = normalize(xml), normalize(other)
        conflict = xml is not None and other is not None and left != right
        value = None if conflict else left if xml is not None else right
        if conflict or (value is None and (xml is not None or other is not None)):
            warnings.append("Conflicting or malformed metadata: " + key)
        provenance[key] = dict(xml=xml, apktool=other, conflict=conflict,
            sources=[s for s,v in (("apktool/AndroidManifest.xml",xml),("apktool/apktool.yml",other)) if v is not None])
        return value
    sdk = {key: resolve(key,"sdkInfo",True) for key in ("minSdkVersion","targetSdkVersion")}
    # Android defaults apply only when absent from both representations.
    for key,default in (("minSdkVersion",1),("targetSdkVersion",sdk["minSdkVersion"])):
        if not provenance[key]["sources"]:
            sdk[key] = default
            provenance[key]["rule"] = "Android omitted SDK default"
    if all(v is not None for v in sdk.values()) and sdk["targetSdkVersion"]<sdk["minSdkVersion"]:
        warnings.append("Target SDK is lower than minimum SDK")
        sdk["targetSdkVersion"]=None
    target = sdk["targetSdkVersion"]
    app_node = root.find("application")
    application = attrs(app_node) if app_node is not None else {}
    package = root.get("package","")
    def qualify(name):
        if not name: return ""
        if name.startswith("."): return package + name if package else name
        return package+"."+name if "." not in name and package else name
    activities = {qualify(attrs(e).get("name")):attrs(e) for e in app_node.findall("activity")} if app_node is not None else {}
    components, filters, links, permissions = [], [], [], []
    for e in list(app_node) if app_node is not None else []:
        if e.tag not in {"activity","activity-alias","service","receiver","provider"}: continue
        a = attrs(e)
        name = qualify(a.get("name"))
        explicit = a.get("exported")
        intents = e.findall("intent-filter")
        effective, rule = None, "unresolved exported attribute or SDK"
        if explicit in ("true","false"):
            effective,rule = explicit == "true","explicit exported"
        elif explicit is None and e.tag == "provider":
            effective = False if target is not None and target >= 17 else None
            rule = "target >=17 defaults false, legacy provider also depends on device API"
        elif explicit is None:
            if intents and (target is None or target >= 31):
                rule = "intent filters require explicit export for target >=31, unresolved target remains unknown"
            else:
                effective,rule = bool(intents),"intent-filter default"
        inherited = application.get("permission")
        if e.tag == "activity-alias":
            inherited = activities.get(qualify(a.get("targetActivity")),{}).get("permission",inherited)
        cid = "component:" + e.tag + ":" + name
        components.append(dict(id=cid,type=e.tag,name=name,raw=a,effective_exported=effective,
            reasoning_rule=rule,permission=a.get("permission",inherited),
            read_permission=a.get("readPermission",a.get("permission",inherited)),
            write_permission=a.get("writePermission",a.get("permission",inherited)),
            evidence="apktool/AndroidManifest.xml"))
        for f in intents:
            data = [attrs(d) for d in f.findall("data")]
            filters.append(dict(component=name,actions=[attrs(x).get("name") for x in f.findall("action")],
                categories=[attrs(x).get("name") for x in f.findall("category")],data=data))
            # Data elements combine within a filter. Preserve alternatives without inventing a single URL.
            schemes = sorted({d["scheme"] for d in data if "scheme" in d})
            if schemes: links.append(dict(component=name,schemes=schemes,data=data,
                scheme=schemes[0] if len(schemes)==1 else None,**({"host":data[0]["host"]} if len(data)==1 and "host" in data[0] else {})))
    for e in root:
        tag=e.tag[len(A):] if e.tag.startswith(A) else e.tag
        if tag not in {"uses-permission","uses-permission-sdk-23","permission"}: continue
        if tag!=e.tag: warnings.append("Namespaced permission element retained, platform grant semantics unverified")
        a = attrs(e)
        permissions.append(dict(kind=tag,raw_tag=e.tag,category="declared" if tag=="permission" else "requested",
            name=e.get(A+"name"),raw=a,runtime_grant="unknown",evidence="apktool/AndroidManifest.xml"))
    interpreted = {}
    for key,default,rule in (
        ("debuggable",False,"omitted defaults false"),
        ("allowBackup",True,"omitted defaults true, execution depends on platform backup policy"),
        ("usesCleartextTraffic",target<28 if target is not None else None,
         "target <28 defaults true, target >=28 defaults false, API <23 does not enforce flag")):
        value = application.get(key)
        normalized = value=="true" if value in ("true","false") else default if value is None else None
        if key=="usesCleartextTraffic" and application.get("networkSecurityConfig"):
            normalized=None
            rule += ", networkSecurityConfig takes precedence on API >=24"
        interpreted[key] = dict(raw=value,value=normalized,reasoning_rule=rule,evidence="apktool/AndroidManifest.xml")
    return dict(application=dict(package_name=package,version_name=resolve("versionName","versionInfo"),
            version_code=resolve("versionCode","versionInfo",True)),sdk=sdk,
        manifest=dict(raw=raw,application=application,interpretations=interpreted,
            metadata_provenance=provenance,metadata_warnings=warnings,evidence="apktool/AndroidManifest.xml"),
        permissions=permissions,components=components,intent_filters=filters,deep_links=links)
