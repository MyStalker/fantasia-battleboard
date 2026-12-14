"""Private derived context and visibility-gated status badges."""
from . import toxicity, hex_status, psychic_status

def summary(token):
    result={key:d for key,mod in (("toxicity",toxicity),("hex",hex_status),("psychic",psychic_status)) if (d:=mod.summary(token)) is not None}
    return {"token_id":token["id"],**result} if result else None

def badges(token,*,public=False):
    result=[]
    t=toxicity.summary(token)
    if t and t["severity"] and (not public or token["mystaria_toxicity"]["visibility"]=="player"):
        result.append({"name":f"Toxicity {'I' if t['severity']==1 else 'II'}","icon":"poison"})
    h=token.get("mystaria_hex")
    if h and (h["stage"] or hex_status.coma(token)) and (not public or h["visibility"]=="player"):
        result.append({"name":"Hex Coma" if hex_status.coma(token) else ("","Hexed I","Hexed II","Hex Sickness","Hex Coma")[h["stage"]],"icon":"sparkle"})
    for tr in token.get("mystaria_psychic",[]):
        if tr["severity"] and (not public or tr["visibility"]=="player"):
            result.append({"name":f"{tr['profile'].title()} {'I' if tr['severity']==1 else 'II'}","icon":"sparkle"})
    return result
