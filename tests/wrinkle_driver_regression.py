"""Run with blender -b --factory-startup --python-exit-code 1 --python tests/wrinkle_driver_regression.py.

Synthetic meshes use the built-in standard/MetaHuman shape key maps, so no
Character Creator licensed assets are needed. The add-on itself is imported;
only its logging preference is stubbed for headless execution.
"""
import importlib.util
import pathlib
import sys
import math
import re
import bpy
p = pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('cc_blender_tools',p/'__init__.py',submodule_search_locations=[str(p)])
module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module
spec.loader.exec_module(module)
from cc_blender_tools import wrinkle, vars
from types import SimpleNamespace
vars.prefs=lambda:SimpleNamespace(log_level="WARN")
def run(maps, weight):
    mesh=bpy.data.meshes.new("mesh"); mesh.from_pydata([(0,0,0)],[],[])
    body=bpy.data.objects.new("body",mesh); bpy.context.scene.collection.objects.link(body)
    body.shape_key_add(name="Basis")
    for name in sorted(set(m[0] for m in maps)):
        k=body.shape_key_add(name=name);k.value=0.1
    mat=bpy.data.materials.new("test");mat.use_nodes=True
    node=mat.node_tree.nodes.new('ShaderNodeGroup')
    group=bpy.data.node_groups.new('test group','ShaderNodeTree');node.node_tree=group
    for name in wrinkle.WRINKLE_DRIVERS:
        group.interface.new_socket(name=name,in_out='INPUT',socket_type='NodeSocketFloat')
    body.data.materials.append(mat)
    params={"Wrinkle":{"WrinkleRules":list(wrinkle.WRINKLE_RULES),"WrinkleEaseStrength":[1.0]*len(wrinkle.WRINKLE_RULES),"WrinkleRuleWeights":[weight]*len(wrinkle.WRINKLE_RULES),"WrinkleOverallWeight":0.65}}
    wrinkle.add_wrinkle_mappings(mat,node,body,params)
    bpy.context.scene.frame_set(2);bpy.context.view_layer.update()
    drivers = mat.node_tree.animation_data.drivers
    bad=[]
    for f in drivers:
        try: compile(f.driver.expression,"driver","eval")
        except SyntaxError: bad.append((f.data_path,len(f.driver.expression),f.driver.expression))
        if not f.driver.is_valid: print("INVALID",f.data_path)
    # Check the numeric result of two additive rules against their source
    # mapping, independently of the generated driver text.
    numeric_failures = 0
    for socket_name in ["Value 12CXL", "Value 1BZL"]:
        rule = wrinkle.WRINKLE_DRIVERS[socket_name][1:-1]
        rule_weight, func, region = wrinkle.WRINKLE_RULES[rule]
        assert func == "ADD"
        terms = []
        for pattern, mapped_rule, rmin, rmax in maps:
            if mapped_rule != rule:
                continue
            rmin *= rule_weight
            rmax *= rule_weight
            for key in body.data.shape_keys.key_blocks:
                if re.match(pattern, key.name):
                    if rmin == 0 and rmax == 1:
                        terms.append(key.value)
                    else:
                        w = rule_weight * weight
                        terms.append(rmin*w + (rmax*w-rmin*w)*key.value)
        expected = body[wrinkle.WRINKLE_STRENGTH_PROP] * max(0, pow(
            sum(terms)*body[wrinkle.WRINKLE_REGIONS_PROP][int(region)-1],
            body[wrinkle.WRINKLE_CURVES_PROP][int(region)-1]))
        actual = node.inputs[socket_name].default_value
        matches = math.isclose(actual, expected, rel_tol=2e-6, abs_tol=1e-8)
        numeric_failures += not matches
        print("NUMERIC", socket_name, actual, expected, matches)
    print("RESULT",len(drivers),len(bad),"max",max(len(f.driver.expression) for f in drivers),bad)
    return len(bad), numeric_failures
cases = [(wrinkle.WRINKLE_MAPPINGS_STD, 1.0), (wrinkle.WRINKLE_MAPPINGS_STD, 0.75),
         (wrinkle.WRINKLE_MAPPINGS_MH, 0.123456), (wrinkle.WRINKLE_MAPPINGS_MH, 0.0016373007474808077)]
results = [run(maps, weight) for maps, weight in cases]
bad = sum(r[0] for r in results)
numeric_failures = sum(r[1] for r in results)
assert bad == 0 and numeric_failures == 0, f"{bad} invalid syntax drivers; {numeric_failures} incorrect numeric outputs"
