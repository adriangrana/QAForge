"""Scalar extension with boundary controls and genuine isolated HTTP fixtures."""
import json
import pytest

from qaforge.api_scalar_rules import validate_rule, scalar, matches
from qaforge.api_json_contract import compile_contract, assess
from qaforge.api_json_saved import canonical_contract, verify_saved
from qaforge.api_json_job import preset_bytes, preset_digest, validate_result
from qaforge.api_json_runner import run


@pytest.mark.parametrize("rule,value,expected", [
    ({"type":"integer","minimum":2,"maximum":4},2,True),
    ({"type":"integer","minimum":2,"maximum":4},4,True),
    ({"type":"integer","minimum":2,"maximum":4},1,False),
    ({"type":"integer","minimum":2,"maximum":4},5,False),
    ({"type":"integer","exclusiveMinimum":2,"exclusiveMaximum":4},2,False),
    ({"type":"integer","exclusiveMinimum":2,"exclusiveMaximum":4},3,True),
    ({"type":"integer","exclusiveMinimum":2,"exclusiveMaximum":4},4,False),
    ({"type":"string","minLength":1,"maxLength":2},"é🙂",True),
    ({"type":"string","minLength":1,"maxLength":2},"",False),
    ({"type":"string","minLength":1,"maxLength":2},"abc",False),
    ({"type":"string","enum":["a","b"]},"b",True),
    ({"type":"string","enum":["a","b"]},"c",False),
    ({"type":"integer","enum":[1,2],"minimum":2},1,False),
    ({"type":"integer","enum":[1,2],"minimum":2},2,True),
    ({"type":"boolean","enum":[False]},False,True),
    ({"type":"boolean","enum":[False]},True,False),
    ({"type":"null","enum":[None]},None,True),
])
def test_valid_bounds(rule,value,expected):
    validate_rule(rule)
    assert scalar(value,rule["type"])
    assert matches(value,rule) is expected


@pytest.mark.parametrize("rule", [
    {"type":"integer","minimum":True},
    {"type":"integer","maximum":1.5},
    {"type":"integer","minimum":10**12+1},
    {"type":"integer","minimum":4,"maximum":3},
    {"type":"integer","exclusiveMinimum":2,"exclusiveMaximum":3},
    {"type":"integer","minimum":3,"exclusiveMaximum":3},
    {"type":"integer","const":1,"minimum":2},
    {"type":"integer","enum":[1,2],"minimum":3},
    {"type":"integer","enum":[1,True]},
    {"type":"integer","enum":[1,1]},
    {"type":"integer","enum":list(range(17))},
    {"type":"string","enum":[]},
    {"type":"string","enum":["a"*257]},
    {"type":"string","minLength":-1},
    {"type":"string","maxLength":257},
    {"type":"string","minLength":4,"maxLength":3},
    {"type":"string","minLength":True},
    {"type":"string","pattern":"a.*"},
    {"type":"boolean","minimum":1},
    {"type":"null","maxLength":0},
    {"type":"integer","enum":[1],"const":2},
    {"type":"integer","minimum":0,"maxLength":2},
    {"type":"object"},
    {"type":"integer","multipleOf":2},
])
def test_invalid_rules(rule):
    with pytest.raises(ValueError):
        validate_rule(rule)


def contract_with(property_name,rule,path="/api/inventory"):
    spec=json.loads(preset_bytes())
    spec["paths"]={path:spec["paths"][path]}
    schema=spec["paths"][path]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
    schema["properties"]={property_name:rule}
    schema["required"]=[property_name]
    return canonical_contract(json.dumps(spec).encode())


@pytest.mark.parametrize("rule,expected", [
    ({"type":"integer","minimum":7,"maximum":7},"matched"),
    ({"type":"integer","minimum":8},"value_mismatch"),
    ({"type":"integer","exclusiveMaximum":7},"value_mismatch"),
    ({"type":"integer","enum":[7,9]},"matched"),
    ({"type":"integer","enum":[8,9]},"value_mismatch"),
])
def test_real_inventory(rule,expected):
    raw,digest,count=contract_with("stock",rule)
    assert verify_saved(raw,digest,count)==raw
    result=run(raw,"clean")
    assert result["counts"]=={expected:1}
    assert result["audit"]["accepted"]==1
    assert validate_result(result,"clean",digest,raw)==result
    bad=run(raw,"defective")
    assert bad["counts"]=={"schema_mismatch":1}
    assert validate_result(bad,"defective",digest,raw)==bad


def test_real_version_string_and_status():
    raw,digest,_=contract_with("version",{"type":"string","minLength":10,"maxLength":10,
                                         "enum":["fixture-v1"]}, "/api/version")
    assert run(raw,"clean")["counts"]=={"matched":1}
    assert run(raw,"defective")["counts"]=={"undeclared_status":1}
    assert validate_result(run(raw,"clean"),"clean",digest,raw)["all_matched"]


def test_preserve_old_contract_identity():
    assert preset_digest()=="07c97f38e223a97e28d934e9187751ab8bd73a2b9bc8225226f12c044a4326da"
    assert canonical_contract(preset_bytes())==(preset_bytes(),preset_digest(),3)
    raw,digest,_=contract_with("stock",{"type":"integer","minimum":7})
    _,ops=compile_contract(raw)
    assert assess(200,"application/json",b'{"stock":true}',ops[0][1])=="schema_mismatch"
    assert assess(200,"application/json",b'{"stock":6}',ops[0][1])=="value_mismatch"
