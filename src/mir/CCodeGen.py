"""C99 emission from verified MIR only; no HIR traversal or semantic resolution."""
import math
from checker.TypeInterner import TYPE_UNIT, TYPE_INT, TYPE_U8, TYPE_BOOL, TYPE_FLOAT, TYPE_STR
from codegen.CStrings import quote
from common.Telemetry import CodegenTelemetry
from mir.AsyncLowering import build_cps_plan
from mir.Nodes import Place
from mir.Optimizer import eliminate_dead_functions
from mir.Verifier import Verifier
from compiler.StdlibIdentity import stdlib_declaration


_READONLY_RUNTIME_FOR_BORROW = frozenset({
    'wysna_builtin_len', 'wysna_contains', 'wysna_index_get_owned_at', 'wysna_index_get_at',
    'wysna_index_get_owned', 'wysna_index_get', 'wysna_dict_get', 'wysna_dict_keys',
    'wysna_dict_values', 'wysna_builtin_dict_items', 'wysna_builtin_json_parse',
    'wysna_builtin_json_parse_int', 'wysna_builtin_json_get_int', 'wysna_builtin_json_get_bool',
    'wysna_builtin_json_get_str', 'wysna_builtin_json_get_float', 'wysna_builtin_json_quote_str',
    'wysna_builtin_enumerate', 'wysna_builtin_slice', 'wysna_builtin_str',
    'wysna_str_trim', 'wysna_str_to_lower', 'wysna_str_to_upper', 'wysna_str_split',
    'wysna_str_starts_with', 'wysna_str_ends_with', 'wysna_str_replace',
    'wysna_builtin_ord', 'wysna_builtin_chr', 'wysna_builtin_int', 'wysna_builtin_float',
    'wysna_builtin_u8', 'wysna_builtin_bytes', 'wysna_builtin_join_strings',
    'wysna_builtin_read_file', 'wysna_builtin_write_file',
    'wysna_equal', 'wysna_not_equal', 'wysna_lt', 'wysna_le', 'wysna_gt', 'wysna_ge',
    'wysna_add', 'wysna_neg', 'wysna_not', 'wysna_builtin_print', 'wysna_builtin_eprint',
    'wysna_unwrap_ok', 'wysna_unwrap_err', 'wysna_unwrap_optional', 'wysna_unwrap_success',
    'wysna_enum_payload_owned', 'wysna_builtin_contract_assert_at', 'wysna_builtin_contract_assert',
})

_NONTRAPPING_LEAF_SCALAR_OPS = frozenset({
    'wysna_add', 'wysna_sub', 'wysna_mul', 'wysna_neg', 'wysna_not',
    'wysna_lt', 'wysna_le', 'wysna_gt', 'wysna_ge', 'wysna_equal', 'wysna_not_equal',
})

_READONLY_FN_CANDIDATE_OPS = frozenset({
    'const', 'default', 'clone', 'narrow', 'store', 'release',
    'load_field', 'tuple_get', 'test', 'counter', 'increment',
    'range_count', 'iterate_test', 'iterate_value', 'construct',
    'global_load', 'function',
})

_READONLY_FN_RUNTIME_OPS = _READONLY_RUNTIME_FOR_BORROW | _NONTRAPPING_LEAF_SCALAR_OPS | frozenset({
    'wysna_div_at', 'wysna_mod_at', 'wysna_enum', 'wysna_enum_payload', 'wysna_wrap_result',
})

_SCALAR_VIEW_TYPES = frozenset({TYPE_BOOL, TYPE_INT, TYPE_FLOAT})


class CCodeGen:
    def __init__(self, interner, *, emit_line_directives=False):
        self.interner = interner
        self.emit_line_directives = bool(emit_line_directives)
        self.abi_exports = []
        self._sync_info = None
        self._sync_fns = set()
        self._readonly_fns = set()

    def _compute_readonly_functions(self, module):
        candidates = set()
        by_name = {fn.name: fn for fn in module.functions}
        for fn in module.functions:
            if getattr(fn, 'is_async', False):
                continue
            ok = True
            for b in fn.blocks:
                for op in b.operations:
                    k = op.opcode
                    if k == 'call':
                        continue
                    if k == 'store_place':
                        place = op.data.get('place')
                        if place is not None and place.projections:
                            ok = False
                            break
                        continue
                    if k == 'runtime':
                        if op.data.get('name', '') not in _READONLY_FN_RUNTIME_OPS:
                            ok = False
                            break
                        continue
                    if k not in _READONLY_FN_CANDIDATE_OPS:
                        ok = False
                        break
                if not ok:
                    break
            if ok:
                candidates.add(fn.name)
        readonly = set(candidates)
        changed = True
        while changed:
            changed = False
            for fn_name in list(readonly):
                fn = by_name[fn_name]
                ok = True
                for b in fn.blocks:
                    for op in b.operations:
                        if op.opcode == 'call':
                            callee = op.data.get('name', '')
                            if callee not in readonly and not callee.startswith('wysna_host_math_'):
                                ok = False
                                break
                    if not ok:
                        break
                if not ok:
                    readonly.remove(fn_name)
                    changed = True
        return readonly

    def generate(self, module):
        Verifier(self.interner).verify(module)
        module = eliminate_dead_functions(module)
        self.literal_counter = 0
        self.module = module
        self.functions = {function.name: function for function in module.functions}
        self._sync_fns = {fn.name for fn in module.functions if not getattr(fn, 'is_async', False)}
        self._readonly_fns = self._compute_readonly_functions(module)
        self.layouts = module.layouts
        classes = [layout for layout in module.layouts.values() if layout.kind == 'class']
        lines = ['#include "runtime/wysna_runtime.h"', '/* Verified MIR: explicit CFG, places and ownership. */', '']
        lines += [f'static WVal {slot.name};' for slot in module.globals]
        self.layout_key_symbols = {}
        for idx, (layout_id, layout) in enumerate(module.layouts.items()):
            if layout.kind in ('struct', 'class') and layout.fields:
                sym = f'wysna_keys_{idx}'
                self.layout_key_symbols[layout_id] = sym
                keys_literal = ', '.join(quote(name) for name, _ in layout.fields)
                lines.append(f'static const char* const {sym}[{len(layout.fields)}] = {{ {keys_literal} }};')
        lines += [f'static const WClassVTable wysna_vtable_{layout.name};' for layout in classes]
        for function in module.functions:
            params = ', '.join(self.ctype(function.slots[index].type_id) + ' ' + function.slots[index].name for index in function.params) or 'void'
            lines.append(f'static {self.ctype(function.return_type)} {function.name}({params});')
        if module.library_mode:
            lines.extend(['static bool wysna_web_initialized = false;',
                          'static bool wysna_web_destroyed = false;'])
        wrappers = []
        for name, external in module.externs.items():
            from codegen.ForeignAbi import foreign_wrapper
            prototype, wrapper = foreign_wrapper(name, external['native'], external['signature'])
            if not external['native'].startswith('wysna_host_math_'):
                lines.append(prototype)
            lines.append(f'static WVal {name}(' + (', '.join('WVal v_' + str(i) for i in range(len(external['params']))) or 'void') + ');')
            wrappers.append(wrapper)
        adapters = {}
        for function in module.functions:
            for block in function.blocks:
                for operation in block.operations:
                    if operation.opcode == 'function':
                        adapters[operation.data['name']] = operation.data
        for name, data in adapters.items():
            raw_arguments = (['environment'] if data['captured'] else []) + [f'argv[{index}]' for index in range(data['arity'])]
            arguments, returned, boxed = self.abi_call(name, raw_arguments)
            expression = name + '(' + ', '.join(arguments) + ')'
            if not boxed:
                expression = self.box_expression(expression, returned)
            lines.append(f'static WVal wysna_adapter_{name}(WVal environment, int32_t argc, const WVal* argv) {{')
            lines.append('    (void)environment; (void)argv;')
            lines.append(f'    if (argc != {data["arity"]}) wysna_runtime_fail("W4003", "Call arity mismatch");')
            lines.append(f'    return {expression};\n}}')
        lines.extend(wrappers)
        for function in module.functions:
            lines.extend(self.function(function))
        if module.library_mode:
            lines.extend(self.browser_exports(module))
        emitted = set()
        for layout in classes:
            entries = []
            for name, arity in module.virtual_slots:
                method = layout.methods.get(name)
                if method is None or len(method[1]) != arity:
                    entries.append('NULL')
                    continue
                owner, parameters, returned = method
                adapter = f'wysna_vinvoke_{owner}__{name}'
                entries.append(adapter)
                if adapter not in emitted:
                    emitted.add(adapter)
                    target = f'wysna_method_{owner}__{name}'
                    arguments, returned, boxed = self.abi_call(target, ['receiver'] + [f'argv[{index}]' for index in range(arity)])
                    call = target + '(' + ', '.join(arguments) + ')'
                    if not boxed:
                        call = self.box_expression(call, returned)
                    lines.append(f'static WVal {adapter}(WVal receiver, int32_t argc, const WVal* argv) {{ (void)argc; (void)argv; return {call}; }}')
            if entries:
                lines.append(f'static const WInvoke wysna_slots_{layout.name}[{len(entries)}] = {{ ' + ', '.join(entries) + ' };')
                lines.append(f'static const WClassVTable wysna_vtable_{layout.name} = {{ {len(entries)}, wysna_slots_{layout.name} }};')
            else:
                lines.append(f'static const WClassVTable wysna_vtable_{layout.name} = {{ 0, NULL }};')
        entry_call = self.box_expression('wysna_program()', self.functions['wysna_program'].return_type)
        if module.library_mode:
            lines.extend(['int32_t wysna_web_init(void) {',
                          '    if (wysna_web_destroyed) return 2;',
                          '    if (wysna_web_initialized) return 1;',
                          '    wysna_init_args(0, NULL);',
                          '    WVal _t_init = ' + entry_call + ';',
                          '    if (wysna_is_err(_t_init)) {',
                          '        wysna_release(_t_init);',
                          '        wysna_runtime_cleanup();',
                          '        wysna_web_destroyed = true;',
                          '        return 3;',
                          '    }',
                          '    wysna_release(_t_init);',
                          '    wysna_web_initialized = true;',
                          '    return 0;',
                          '}',
                          'void wysna_web_destroy(void) {',
                          '    if (wysna_web_destroyed) return;'])
            lines.extend(f'    wysna_release({slot.name});' for slot in reversed(module.globals))
            lines.extend(['    wysna_web_initialized = false;',
                          '    wysna_web_destroyed = true;',
                          '    wysna_runtime_cleanup();',
                          '}'])
        else:
            lines.extend(['int main(int argc, char** argv) {', '    wysna_init_args(argc, argv);',
                          '    WVal _t_main = ' + entry_call + ';',
                          '    int status = wysna_entry_status(_t_main);',
                          '    wysna_release(_t_main);'])
            lines.extend(f'    wysna_release({slot.name});' for slot in reversed(module.globals))
            lines.extend(['    wysna_runtime_cleanup();', '    return status;', '}'])
        source = '\n'.join(lines) + '\n'
        self.telemetry = CodegenTelemetry(len(module.functions) + len(wrappers) + len(adapters),
                                          len([layout for layout in module.layouts.values() if layout.kind == 'struct']),
                                          module.enum_count, len(classes), len(source.splitlines()), len(source.encode()))
        return source

    def browser_exports(self, module):
        """Emit a generated C ABI for explicitly public scalar and UTF-8 functions."""
        allowed = {TYPE_INT: 'int', TYPE_FLOAT: 'float', TYPE_BOOL: 'bool',
                   TYPE_UNIT: 'unit', TYPE_STR: 'str'}
        exports = sorted(module.exports, key=lambda item: item['name'])
        lines = ['static bool wysna_web_entered = false;',
                 'static bool wysna_web_enter(void) {',
                 '    if (!wysna_web_initialized || wysna_web_destroyed || wysna_web_entered) return false;',
                 '    wysna_web_entered = true;',
                 '    return true;',
                 '}',
                 'static void wysna_web_leave(void) { wysna_web_entered = false; }',
                 'uint32_t wysna_web_alloc(uint32_t size) {',
                 '    if (size == 0) size = 1;',
                 '    return (uint32_t)(uintptr_t)malloc((size_t)size);',
                 '}',
                 'void wysna_web_free(uint32_t pointer) { free((void*)(uintptr_t)pointer); }']
        for index, export in enumerate(exports):
            function = self.functions.get(export['function'])
            if function is None or export['fallible']:
                continue
            param_types = [function.slots[param_id].type_id for param_id in function.params]
            return_type = function.return_type
            if any(type_id not in allowed for type_id in param_types) or return_type not in allowed:
                continue
            if any(type_id == TYPE_UNIT for type_id in param_types):
                continue

            name = f'wysna_web_call_{index}'
            signature = []
            call_arguments = []
            setup = []
            cleanup = []
            precheck = []
            for param_index, type_id in enumerate(param_types):
                if type_id == TYPE_STR:
                    pointer = f'arg{param_index}_pointer'
                    length = f'arg{param_index}_length'
                    value = f'arg{param_index}'
                    signature.extend([f'uint32_t {pointer}', f'uint32_t {length}'])
                    precheck.extend([
                        f'    if ({pointer} == 0 && {length} != 0) return 1;',
                        f'    if ({length} == UINT32_MAX) return 1;',
                    ])
                    prior_cleanup = ' '.join(cleanup)
                    setup.extend([
                        f'    char* copy{param_index} = (char*)malloc((size_t){length} + 1);',
                        f'    if (!copy{param_index}) {{ {prior_cleanup} wysna_web_leave(); return 2; }}',
                        f'    if ({length}) memcpy(copy{param_index}, (const void*)(uintptr_t){pointer}, (size_t){length});',
                        f'    copy{param_index}[{length}] = 0;',
                        f'    WVal {value} = wysna_owned_str_n(copy{param_index}, (size_t){length});',
                    ])
                    cleanup.append(f'    wysna_release({value});')
                    call_arguments.append(value)
                elif type_id == TYPE_BOOL:
                    value = f'arg{param_index}'
                    signature.append(f'uint32_t {value}')
                    call_arguments.append(f'({value} != 0)')
                elif type_id == TYPE_INT:
                    value = f'arg{param_index}'
                    signature.append(f'int64_t {value}')
                    call_arguments.append(value)
                elif type_id == TYPE_FLOAT:
                    value = f'arg{param_index}'
                    signature.append(f'double {value}')
                    call_arguments.append(value)
            output_type = allowed[return_type]
            if output_type != 'unit':
                signature.append('uint32_t output_pointer')
                precheck.append('    if (output_pointer == 0) return 1;')
            lines.append(f'int32_t {name}({", ".join(signature) if signature else "void"}) {{')
            lines.extend(precheck)
            lines.append('    if (!wysna_web_enter()) return 3;')
            lines.extend(setup)
            call = export['function'] + '(' + ', '.join(call_arguments) + ')'
            if output_type == 'unit':
                lines.append(f'    {call};')
            elif output_type == 'str':
                lines.extend([
                    f'    WVal returned = {call};',
                    '    if (wysna_tag(returned) != W_STR) { wysna_release(returned); ' + ' '.join(cleanup) + ' wysna_web_leave(); return 4; }',
                    '    char ret_scratch[7];',
                    '    size_t ret_len = 0;',
                    '    const char* ret_data = wysna_str_bytes(returned, ret_scratch, &ret_len);',
                    '    if (ret_len > UINT32_MAX) { wysna_release(returned); ' + ' '.join(cleanup) + ' wysna_web_leave(); return 5; }',
                    '    uint32_t length = (uint32_t)ret_len;',
                    '    uint32_t pointer = length ? wysna_web_alloc(length) : 0;',
                    '    if (length && pointer == 0) { wysna_release(returned); ' + ' '.join(cleanup) + ' wysna_web_leave(); return 2; }',
                    '    if (length) memcpy((void*)(uintptr_t)pointer, ret_data, length);',
                    '    ((uint32_t*)(uintptr_t)output_pointer)[0] = pointer;',
                    '    ((uint32_t*)(uintptr_t)output_pointer)[1] = length;',
                    '    wysna_release(returned);',
                ])
            else:
                c_type = {'int': 'int64_t', 'float': 'double', 'bool': 'uint32_t'}[output_type]
                expression = {'int': call, 'float': call,
                              'bool': f'({call} ? 1u : 0u)'}[output_type]
                lines.extend([
                    f'    {c_type} returned = {expression};',
                    f'    *(({c_type}*)(uintptr_t)output_pointer) = returned;',
                ])
            lines.extend(cleanup)
            lines.extend(['    wysna_web_leave();', '    return 0;', '}'])
            self.abi_exports.append({
                'name': export['name'], 'symbol': name,
                'params': [allowed[type_id] for type_id in param_types],
                'return': output_type,
            })
        return lines

    @staticmethod
    def ctype(type_id):
        return {TYPE_INT: 'int64_t', TYPE_U8: 'uint8_t', TYPE_FLOAT: 'double', TYPE_BOOL: 'bool'}.get(type_id, 'WVal')

    @staticmethod
    def box_expression(expression, type_id):
        constructor = {TYPE_INT: 'wysna_int', TYPE_U8: 'wysna_int', TYPE_FLOAT: 'wysna_float', TYPE_BOOL: 'wysna_bool'}.get(type_id)
        return constructor + '(' + expression + ')' if constructor else expression

    @staticmethod
    def unbox_expression(expression, type_id, consume=False):
        if consume and type_id == TYPE_INT:
            return 'wysna_consume_int(' + expression + ')'
        if consume and type_id == TYPE_U8:
            return 'wysna_consume_u8(' + expression + ')'
        extractor = {TYPE_INT: 'wysna_as_int', TYPE_U8: 'wysna_as_u8', TYPE_FLOAT: 'wysna_as_float', TYPE_BOOL: 'wysna_as_bool'}.get(type_id)
        return extractor + '(' + expression + ')' if extractor else expression

    def value(self, index, move=False):
        slot = self.slots[index]
        if slot.storage == 'value':
            return f'wysna_move(&{self.name(index)})' if move else self.name(index)
        if slot.type_id == TYPE_INT and not move:
            return f'wysna_borrow_int({self.name(index)})'
        return self.box_expression(self.name(index), slot.type_id)

    def scalar(self, index):
        slot = self.slots[index]
        return self.unbox_expression(self.name(index), slot.type_id) if slot.storage == 'value' else self.name(index)

    def abi_call(self, name, boxed_arguments, arg_ids=None):
        function = self.functions.get(name)
        if function is None:
            return boxed_arguments, self.module.externs[name]['return_type'], True
        parameters = [function.slots[index].type_id for index in function.params]
        arguments = []
        for i, (boxed_val, param_type) in enumerate(zip(boxed_arguments, parameters)):
            if arg_ids is not None:
                arg_id = arg_ids[i]
                arg_slot = self.slots[arg_id]
                if arg_slot.storage != 'value' and self.ctype(param_type) != 'WVal':
                    arguments.append(self.name(arg_id))
                    continue
            arguments.append(self.unbox_expression(boxed_val, param_type))
        returned = function.return_type
        return arguments, returned, self.ctype(returned) == 'WVal'

    def name(self, index):
        slot = self.slots[index]
        return slot.name if slot.parameter or index < 0 else f'_m{index}'

    def array(self, arguments):
        return '(WVal[]){ ' + ', '.join(arguments) + ' }' if arguments else 'NULL'

    @staticmethod
    def _parallel_runtime_helper(function):
        for name, arity in (('parallel_map', 2), ('parallel_batch', 3), ('parallel_filter', 2)):
            if stdlib_declaration(function, 'algorithms', name, arity):
                return 'wysna_' + name
        return None

    @staticmethod
    def _async_runtime_helper(function):
        if stdlib_declaration(function, 'async', '_spawn_handle', 1):
            return 'wysna_async_spawn_handle'
        if stdlib_declaration(function, 'async', '_take_task_value', 2):
            return 'wysna_spawn_take_option'
        return None

    @staticmethod
    def _bytes_runtime_helper(function):
        for name, arity in (('byte_len', 1), ('byte_at', 2), ('slice_bytes', 3),
                            ('_utf8_error_offset', 1), ('_utf8_from_valid_bytes', 1)):
            if stdlib_declaration(function, 'bytes', name, arity):
                return name
        return None

    @staticmethod
    def _math_runtime_helper(function):
        math_unary = (
            'sqrt', 'sin', 'cos', 'tan', 'asin', 'acos', 'atan',
            'floor', 'ceil', 'round', 'trunc', 'log', 'log2', 'log10', 'exp',
        )
        for name in math_unary:
            if stdlib_declaration(function, 'math', name, 1):
                return ('wysna_host_math_' + name, 1, False)
        if stdlib_declaration(function, 'math', 'abs', 1):
            return ('wysna_host_math_fabs', 1, False)
        for name in ('pow', 'atan2', 'hypot', 'fmod'):
            if stdlib_declaration(function, 'math', name, 2):
                return ('wysna_host_math_' + name, 2, False)
        for name in ('is_nan', 'is_inf', 'is_finite'):
            if stdlib_declaration(function, 'math', name, 1):
                return ('wysna_host_math_' + name, 1, True)
        return None

    @staticmethod
    def _native_stdlib_helper(function):
        if stdlib_declaration(function, 'encoding', 'encode_base64_with_alphabet', 3):
            return 'base64_encode'
        if stdlib_declaration(function, 'encoding', 'decode_base64_impl', 4):
            return 'base64_decode'
        if stdlib_declaration(function, 'csv', 'parse', 1):
            return 'csv_parse'
        if stdlib_declaration(function, 'parse', 'parse_int', 1):
            return 'parse_int'
        return None

    def _stdlib_error_struct_name(self, function):
        ret_entry = self.interner.get_entry(function.return_type)
        if ret_entry is None or ret_entry.tag != 'result' or len(ret_entry.data) < 2:
            return None
        err_tid = ret_entry.data[1]
        if err_tid in self.layouts:
            return self.layouts[err_tid].name
        err_entry = self.interner.get_entry(err_tid)
        return err_entry.data if err_entry is not None else None

    @staticmethod
    def _display_fn_name(name):
        raw = name[9:] if name.startswith('wysna_fn_') else name
        if raw.startswith('__wysna_module_'):
            end = raw.find('__', 15)
            if end >= 0:
                raw = raw[end + 2:]
        return raw

    def _is_skipped_unit_op(self, function, operation):
        kind = operation.opcode
        if kind in ('const', 'default'):
            return operation.result is not None and self.slots[operation.result].type_id == TYPE_UNIT
        if kind == 'release':
            return len(operation.args) == 1 and self.slots[operation.args[0]].type_id == TYPE_UNIT
        if kind in ('clone', 'store'):
            return (operation.result is not None and len(operation.args) == 1
                    and self.slots[operation.result].type_id == TYPE_UNIT
                    and self.slots[operation.args[0]].type_id == TYPE_UNIT)
        if kind == 'store_place':
            place = operation.data.get('place')
            return (place is not None and place.root >= 0 and not place.projections
                    and len(operation.args) == 1
                    and self.slots[place.root].type_id == TYPE_UNIT
                    and self.slots[operation.args[0]].type_id == TYPE_UNIT)
        return False

    def _analyze_sync_function(self, function):
        blocks = function.blocks
        preds = {b.id: [] for b in blocks}
        by_id = {b.id: b for b in blocks}
        definitions = {}
        place_defs = {}
        iter_test_counts = {}
        counter_ops = {}
        inc_blocks = {}
        back_edges = {}

        for b in blocks:
            if b.terminator:
                for target in b.terminator.targets:
                    if target in preds:
                        preds[target].append(b.id)
                    if target <= b.id:
                        back_edges.setdefault(target, []).append(b.id)
            for op in b.operations:
                if op.result is not None:
                    definitions[op.result] = definitions.get(op.result, 0) + 1
                if op.opcode == 'store_place':
                    pl = op.data.get('place')
                    if pl is not None and not pl.projections and pl.root >= 0:
                        place_defs[pl.root] = place_defs.get(pl.root, 0) + 1
                if op.opcode == 'iterate_test' and not op.data.get('range') and len(op.args) == 2:
                    c = op.args[0]
                    iter_test_counts[c] = iter_test_counts.get(c, 0) + 1
                if op.opcode == 'counter' and op.result is not None:
                    counter_ops.setdefault(op.result, []).append(b.id)
                if op.opcode == 'increment':
                    targets = set(op.args)
                    if op.result is not None:
                        targets.add(op.result)
                    for c in targets:
                        inc_blocks.setdefault(c, []).append((b.id, op))

        hoisted_counters = {}  # counter -> (iterable, loop_blocks_set, source)
        entry_inits = {}       # preheader_bid -> list[(counter, iterable, source)]
        for b in blocks:
            for op in b.operations:
                if op.opcode != 'iterate_test' or op.data.get('range') or len(op.args) != 2:
                    continue
                counter, iterable = op.args
                if counter in hoisted_counters:
                    continue
                if iter_test_counts.get(counter, 0) != 1:
                    continue
                if len(counter_ops.get(counter, ())) != 1:
                    continue
                incs = inc_blocks.get(counter, ())
                if not incs:
                    continue
                latches = []
                valid_incs = True
                for lb_id, inc_op in incs:
                    lb = by_id[lb_id]
                    if (inc_op.result != counter or inc_op.args != (counter,)
                            or not lb.terminator or lb.terminator.kind != 'goto'
                            or lb.terminator.targets != (b.id,)):
                        valid_incs = False
                        break
                    latches.append(lb_id)
                if not valid_incs or not latches:
                    continue
                if definitions.get(counter, 0) != 1 + len(latches):
                    continue
                if iterable < 0 or iterable not in self.slots:
                    continue
                iter_entry = self.interner.get_entry(self.slots[iterable].type_id)
                if iter_entry is None or iter_entry.tag != 'list':
                    continue

                in_loop = {b.id}
                work = []
                for l_id in latches:
                    if l_id not in in_loop:
                        in_loop.add(l_id)
                        work.append(l_id)
                while work:
                    cur = work.pop()
                    for p in preds.get(cur, ()):
                        if p not in in_loop:
                            in_loop.add(p)
                            work.append(p)

                reducible = True
                for lb_id in in_loop:
                    if lb_id != b.id:
                        for p in preds.get(lb_id, ()):
                            if p not in in_loop:
                                reducible = False
                                break
                    if not reducible:
                        break
                if not reducible:
                    continue

                entry_preds = [p for p in preds.get(b.id, ()) if p not in in_loop]
                if not entry_preds:
                    continue
                if any(not by_id[p].terminator or by_id[p].terminator.kind != 'goto'
                       or by_id[p].terminator.targets != (b.id,) for p in entry_preds):
                    continue

                immutable = True
                for lb_id in in_loop:
                    for kop in by_id[lb_id].operations:
                        if kop.result == iterable:
                            immutable = False
                            break
                        place = kop.data.get('place')
                        if place is not None and place.root == iterable and kop.opcode in ('mutate', 'store_place'):
                            immutable = False
                            break
                        if kop.opcode == 'release' and kop.args == (iterable,):
                            immutable = False
                            break
                        if any(kop.args[m] == iterable for m in kop.moves):
                            immutable = False
                            break
                    if not immutable:
                        break
                if not immutable:
                    continue

                hoisted_counters[counter] = (iterable, in_loop, op.source)
                for p in entry_preds:
                    entry_inits.setdefault(p, []).append((counter, iterable, op.source))

        # Check borrowed non-scalar items produced inside hoisted loops.
        borrowed_items = {}  # item_slot -> counter_slot
        sync_fns = {fn.name for fn in self.module.functions if not getattr(fn, 'is_async', False)}
        terminator_vals = {b.terminator.value for b in blocks if b.terminator and b.terminator.value is not None}
        for b in blocks:
            for op in b.operations:
                if op.opcode != 'iterate_value' or op.data.get('range') or len(op.args) != 2:
                    continue
                iterable, counter = op.args
                if counter not in hoisted_counters:
                    continue
                h_iter, in_loop, _ = hoisted_counters[counter]
                if iterable != h_iter or b.id not in in_loop:
                    continue
                item = op.result
                if item is None or item not in self.slots:
                    continue
                slot = self.slots[item]
                if slot.parameter or slot.storage != 'value' or slot.type_id == TYPE_UNIT:
                    continue
                if definitions.get(item, 0) != 1 or place_defs.get(item, 0) != 0 or item in terminator_vals:
                    continue
                safe = True
                for kb in blocks:
                    for kop in kb.operations:
                        place = kop.data.get('place')
                        if place is not None and place.root == item:
                            safe = False
                            break
                        used_in_proj = (
                            place is not None
                            and any(proj.kind == 'index' and proj.index == item for proj in place.projections)
                        )
                        used_in_args = item in kop.args
                        if not used_in_args and not used_in_proj:
                            continue
                        if kop.opcode == 'release' and kop.args == (item,) and not used_in_proj:
                            continue
                        if kb.id not in in_loop:
                            safe = False
                            break
                        if used_in_args:
                            if any(kop.args[m] == item for m in kop.moves):
                                safe = False
                                break
                            kcode = kop.opcode
                            if kcode in ('indirect', 'virtual', 'function', 'global_store'):
                                safe = False
                                break
                            if kcode == 'call' and kop.data.get('name') not in sync_fns:
                                safe = False
                                break
                            if kcode == 'runtime' and kop.data.get('name') not in _READONLY_RUNTIME_FOR_BORROW:
                                safe = False
                                break
                    if not safe:
                        break
                if safe:
                    borrowed_items[item] = counter

        readonly_fns = self._readonly_fns or self._compute_readonly_functions(self.module)
        borrowed_readonly_slots = set()
        if function.name in readonly_fns:
            param_rooted = {s.id for s in function.slots if s.parameter and s.storage == 'value'}
            changed_ro = True
            while changed_ro:
                changed_ro = False
                for b in blocks:
                    for op in b.operations:
                        if op.opcode == 'load_field' and len(op.args) == 1:
                            src = op.args[0]
                        elif op.opcode == 'runtime' and op.data.get('name') == 'wysna_unwrap_optional' and len(op.args) == 1:
                            src = op.args[0]
                        else:
                            continue
                        tmp = op.result
                        if (tmp is None or tmp < 0 or tmp in borrowed_readonly_slots or tmp in borrowed_items
                                or self.slots[tmp].parameter or self.slots[tmp].storage != 'value'
                                or self.slots[tmp].type_id == TYPE_UNIT
                                or definitions.get(tmp, 0) != 1 or place_defs.get(tmp, 0) != 0
                                or tmp in terminator_vals or src not in param_rooted):
                            continue
                        safe = True
                        for kb in blocks:
                            for kop in kb.operations:
                                if kop is op:
                                    continue
                                place = kop.data.get('place')
                                in_proj = place is not None and any(proj.kind == 'index' and proj.index == tmp for proj in place.projections)
                                is_root = place is not None and place.root == tmp
                                in_args = tmp in kop.args
                                if not is_root and not in_args and not in_proj:
                                    continue
                                if is_root or in_proj:
                                    safe = False
                                    break
                                if kop.opcode == 'release' and kop.args == (tmp,):
                                    continue
                                if any(kop.args[m] == tmp for m in kop.moves):
                                    safe = False
                                    break
                                kcode = kop.opcode
                                if kcode in ('load_field', 'tuple_get', 'test', 'clone', 'iterate_test', 'iterate_value'):
                                    continue
                                if kcode == 'runtime' and kop.data.get('name') in _READONLY_RUNTIME_FOR_BORROW:
                                    continue
                                if kcode == 'call' and kop.data.get('name') in readonly_fns:
                                    continue
                                safe = False
                                break
                            if not safe:
                                break
                        if safe:
                            borrowed_readonly_slots.add(tmp)
                            param_rooted.add(tmp)
                            changed_ro = True

        immutable_lists = set()
        release_idx_in_block = {}
        for lst_slot in function.slots:
            lst = lst_slot.id
            if lst_slot.type_id in (TYPE_UNIT, TYPE_INT, TYPE_FLOAT, TYPE_BOOL, TYPE_STR):
                continue
            lst_entry = self.interner.get_entry(lst_slot.type_id)
            if lst_entry is None or lst_entry.tag != 'list' or lst_entry.data == TYPE_U8:
                continue
            expected_defs = 0 if lst_slot.parameter else 1
            if definitions.get(lst, 0) != expected_defs or place_defs.get(lst, 0) != 0:
                continue
            lst_ok = True
            for kb in blocks:
                first_rel = -1
                for ko_i, kop in enumerate(kb.operations):
                    place = kop.data.get('place')
                    if place is not None and place.root == lst and kop.opcode in ('mutate', 'store_place'):
                        lst_ok = False
                        break
                    if any(kop.args[m] == lst for m in kop.moves):
                        lst_ok = False
                        break
                    if kop.opcode == 'release' and kop.args == (lst,):
                        if not kb.terminator or kb.terminator.kind != 'return':
                            lst_ok = False
                            break
                        if first_rel < 0:
                            first_rel = ko_i
                if not lst_ok:
                    break
                if first_rel >= 0:
                    release_idx_in_block[(kb.id, lst)] = first_rel
            if lst_ok:
                immutable_lists.add(lst)

        def _borrowed_list_uses_safe(cand, lst, def_bi, def_oi):
            for kb_i, kb in enumerate(blocks):
                rel_pos = release_idx_in_block.get((kb.id, lst), -1)
                for ko_i, kop in enumerate(kb.operations):
                    if kb_i == def_bi and ko_i == def_oi:
                        continue
                    place = kop.data.get('place')
                    in_proj = place is not None and any(proj.kind == 'index' and proj.index == cand for proj in place.projections)
                    is_root = place is not None and place.root == cand
                    in_args = cand in kop.args
                    if not is_root and not in_args and not in_proj:
                        continue
                    if kop.opcode == 'release' and kop.args == (cand,) and not is_root and not in_proj:
                        continue
                    if rel_pos >= 0 and ko_i >= rel_pos:
                        return False
                    if in_proj:
                        return False
                    if is_root:
                        if (kop.opcode == 'store_place' and not in_args
                                and len(place.projections) == 1 and place.projections[0].kind == 'field'):
                            p_owner = self.interner.get_entry(place.projections[0].owner_type)
                            if p_owner is not None and p_owner.tag == 'class':
                                continue
                        return False
                    if any(kop.args[m] == cand for m in kop.moves):
                        return False
                    kcode = kop.opcode
                    if kcode in ('load_field', 'tuple_get', 'test', 'clone'):
                        continue
                    if kcode == 'runtime' and kop.data.get('name') in _READONLY_RUNTIME_FOR_BORROW:
                        continue
                    if kcode == 'call' and kop.data.get('name') in sync_fns:
                        continue
                    return False
            return True

        def _borrowed_list_cand_eligible(slot_id, lst):
            if (slot_id is None or slot_id < 0 or slot_id == lst or self.slots[slot_id].parameter
                    or self.slots[slot_id].storage != 'value' or self.slots[slot_id].type_id == TYPE_UNIT
                    or definitions.get(slot_id, 0) != 1 or place_defs.get(slot_id, 0) != 0
                    or slot_id in terminator_vals or slot_id in borrowed_items
                    or slot_id in borrowed_readonly_slots or slot_id in borrowed_list_gets):
                return False
            return True

        borrowed_list_gets = set()
        for bi, b in enumerate(blocks):
            for oi, op in enumerate(b.operations):
                if op.opcode != 'runtime' or op.data.get('name') != 'wysna_index_get_owned_at' or len(op.args) != 2:
                    continue
                lst, idx_id = op.args
                tmp = op.result
                if lst not in immutable_lists or idx_id < 0 or self.slots[idx_id].type_id != TYPE_INT:
                    continue
                if not _borrowed_list_cand_eligible(tmp, lst):
                    continue
                if _borrowed_list_uses_safe(tmp, lst, bi, oi):
                    borrowed_list_gets.add(tmp)
                    continue
                # Also forward single same-block move into an immutable local (`store dest = move(tmp)`).
                store_ko = -1
                store_dest = -1
                fwd_ok = True
                for kb_i, kb in enumerate(blocks):
                    for ko_i, kop in enumerate(kb.operations):
                        if kb_i == bi and ko_i == oi:
                            continue
                        place = kop.data.get('place')
                        in_proj = place is not None and any(proj.kind == 'index' and proj.index == tmp for proj in place.projections)
                        is_root = place is not None and place.root == tmp
                        in_args = tmp in kop.args
                        if not is_root and not in_args and not in_proj:
                            continue
                        if kop.opcode == 'release' and kop.args == (tmp,) and not is_root and not in_proj:
                            if kb_i == bi and ko_i <= oi:
                                fwd_ok = False
                                break
                            continue
                        if (kb_i == bi and ko_i > oi and store_ko < 0 and not is_root and not in_proj
                                and kop.opcode == 'store' and kop.args == (tmp,) and 0 in kop.moves):
                            store_ko = ko_i
                            store_dest = kop.result
                            continue
                        fwd_ok = False
                        break
                    if not fwd_ok:
                        break
                rel_pos = release_idx_in_block.get((b.id, lst), -1)
                if fwd_ok and store_ko >= 0 and (rel_pos < 0 or store_ko < rel_pos) and _borrowed_list_cand_eligible(store_dest, lst):
                    premature_rel = any(
                        kop.opcode == 'release' and kop.args == (tmp,)
                        for kop in b.operations[oi + 1:store_ko]
                    )
                    if not premature_rel and _borrowed_list_uses_safe(store_dest, lst, bi, store_ko):
                        borrowed_list_gets.add(tmp)
                        borrowed_list_gets.add(store_dest)

        elided_receiver_src = {}
        elided_clone_ops = set()
        for bi, b in enumerate(blocks):
            ops = b.operations
            for oi, op in enumerate(ops):
                if op.opcode != 'clone' or len(op.args) != 1:
                    continue
                tmp = op.result
                src = op.args[0]
                if tmp is None or tmp < 0 or src < 0 or tmp == src:
                    continue
                if self.slots[tmp].parameter or definitions.get(tmp, 0) != 1 or place_defs.get(tmp, 0) != 0 or tmp in terminator_vals:
                    continue
                if tmp in borrowed_items or tmp in borrowed_readonly_slots or tmp in borrowed_list_gets:
                    continue
                tmp_slot = self.slots[tmp]
                src_slot = self.slots[src]
                if tmp_slot.storage != 'value' or src_slot.storage != 'value':
                    continue
                root = src
                seen_chain = set()
                while root in elided_receiver_src and root not in seen_chain:
                    seen_chain.add(root)
                    root = elided_receiver_src[root]
                tmp_entry = self.interner.get_entry(tmp_slot.type_id)
                root_entry = self.interner.get_entry(self.slots[root].type_id)
                is_class_pair = (
                    tmp_entry is not None and root_entry is not None
                    and tmp_entry.tag == 'class' and root_entry.tag == 'class'
                )
                last_use_idx = -1
                first_release_idx = -1
                safe = True
                for kb_i, kb in enumerate(blocks):
                    for ko_i, kop in enumerate(kb.operations):
                        if kb_i == bi and ko_i == oi:
                            continue
                        place = kop.data.get('place')
                        in_proj = place is not None and any(proj.kind == 'index' and proj.index == tmp for proj in place.projections)
                        is_root = place is not None and place.root == tmp
                        in_args = tmp in kop.args
                        if not is_root and not in_args and not in_proj:
                            continue
                        if kop.opcode == 'release' and kop.args == (tmp,) and not is_root and not in_proj:
                            if kb_i == bi and (first_release_idx < 0 or ko_i < first_release_idx):
                                first_release_idx = ko_i
                            continue
                        if kb_i != bi or ko_i <= oi or in_proj:
                            safe = False
                            break
                        allowed_use = False
                        if (kop.opcode == 'store_place' and is_root and not in_args and is_class_pair
                                and root not in borrowed_items and root not in borrowed_readonly_slots
                                and len(place.projections) == 1
                                and place.projections[0].kind == 'field'):
                            proj_owner = self.interner.get_entry(place.projections[0].owner_type)
                            if proj_owner is not None and proj_owner.tag == 'class':
                                allowed_use = True
                        elif not is_root and not any(kop.args[m] == tmp for m in kop.moves):
                            kcode = kop.opcode
                            if kcode in ('load_field', 'tuple_get', 'test', 'clone'):
                                allowed_use = True
                            elif kcode == 'runtime' and kop.data.get('name') in _READONLY_RUNTIME_FOR_BORROW:
                                allowed_use = True
                            elif kcode == 'call' and kop.data.get('name') in sync_fns:
                                allowed_use = True
                        if not allowed_use:
                            safe = False
                            break
                        if ko_i > last_use_idx:
                            last_use_idx = ko_i
                    if not safe:
                        break
                if not safe or last_use_idx < 0 or (first_release_idx >= 0 and first_release_idx <= last_use_idx):
                    continue
                is_root_class = root_entry is not None and root_entry.tag == 'class'
                for ko_i in range(oi + 1, last_use_idx + 1):
                    kop = ops[ko_i]
                    if kop.result == root:
                        safe = False
                        break
                    if kop.opcode == 'release' and root in kop.args:
                        safe = False
                        break
                    kplace = kop.data.get('place')
                    if kop.opcode in ('store_place', 'mutate') and kplace is not None and kplace.root == root:
                        if not is_root_class or not kplace.projections:
                            safe = False
                            break
                    if any(kop.args[m] == root for m in kop.moves):
                        safe = False
                        break
                if safe:
                    elided_receiver_src[tmp] = root
                    elided_clone_ops.add((bi, oi))

        unit_read = set()
        can_trap = False
        for bi, b in enumerate(blocks):
            if b.terminator:
                if b.terminator.kind == 'unreachable':
                    can_trap = True
                for target in b.terminator.targets:
                    if target <= b.id:
                        can_trap = True
                if b.terminator.value is not None and b.terminator.value >= 0:
                    if self.slots[b.terminator.value].type_id == TYPE_UNIT:
                        unit_read.add(b.terminator.value)
            for op in b.operations:
                if not self._is_skipped_unit_op(function, op):
                    for a in op.args:
                        if a >= 0 and self.slots[a].type_id == TYPE_UNIT:
                            unit_read.add(a)
                    place = op.data.get('place')
                    if place is not None:
                        if place.root >= 0 and self.slots[place.root].type_id == TYPE_UNIT:
                            unit_read.add(place.root)
                        for proj in place.projections:
                            if proj.kind == 'index' and proj.index >= 0 and self.slots[proj.index].type_id == TYPE_UNIT:
                                unit_read.add(proj.index)
                if not can_trap:
                    kcode = op.opcode
                    if kcode in ('const', 'default', 'clone', 'narrow', 'store', 'release', 'load_field'):
                        continue
                    if kcode == 'store_place' and not op.data.get('place').projections:
                        continue
                    if kcode == 'test' and op.data.get('kind') != 'error_type':
                        continue
                    if kcode == 'runtime':
                        rname = op.data.get('name', '')
                        if rname in ('wysna_unwrap_ok', 'wysna_unwrap_err', 'wysna_unwrap_optional'):
                            continue
                        if rname in _NONTRAPPING_LEAF_SCALAR_OPS and all(
                            self.slots[a].storage in ('boolean', 'integer', 'float')
                            and self.slots[a].type_id in (TYPE_BOOL, TYPE_INT, TYPE_FLOAT)
                            for a in op.args
                        ):
                            continue
                    can_trap = True

        natural_loops = []  # list of (header_bid, in_loop_set, entry_preds_list)
        for header_bid in sorted(back_edges):
            latches = back_edges[header_bid]
            in_loop = {header_bid}
            work = []
            for lb_id in latches:
                if lb_id not in in_loop:
                    in_loop.add(lb_id)
                    work.append(lb_id)
            while work:
                cur = work.pop()
                for p in preds.get(cur, ()):
                    if p not in in_loop:
                        in_loop.add(p)
                        work.append(p)
            reducible = True
            for lb_id in in_loop:
                if lb_id != header_bid:
                    for p in preds.get(lb_id, ()):
                        if p not in in_loop:
                            reducible = False
                            break
                if not reducible:
                    break
            if not reducible:
                continue
            entry_preds = [p for p in preds.get(header_bid, ()) if p not in in_loop]
            if not entry_preds:
                continue
            if any(not by_id[p].terminator or by_id[p].terminator.kind != 'goto'
                   or by_id[p].terminator.targets != (header_bid,) for p in entry_preds):
                continue
            natural_loops.append((header_bid, in_loop, entry_preds))

        all_headers = {h for h, _, _ in natural_loops}
        hoisted_scalar_decls = []  # list of (header_bid, lst_slot, is_written)
        entry_scalar_inits = {}    # preheader_bid -> list of (header_bid, lst_slot, is_written)
        scalar_view_for = {}       # (block_id, lst_slot) -> suffix_str f'_{header_bid}_{lst_slot}'
        for header_bid, in_loop, entry_preds in natural_loops:
            if any(h2 != header_bid and h2 in in_loop for h2 in all_headers):
                continue
            cand_written = {}
            for lb_id in in_loop:
                for kop in by_id[lb_id].operations:
                    k = kop.opcode
                    if k == 'runtime' and kop.data.get('name') == 'wysna_index_get_owned_at' and len(kop.args) == 2:
                        recv, idx_id = kop.args
                        if (recv >= 0 and idx_id >= 0 and self.slots[idx_id].type_id == TYPE_INT
                                and kop.result is not None and self.slots[kop.result].type_id in _SCALAR_VIEW_TYPES
                                and self.slots[kop.result].storage in ('boolean', 'integer', 'float')):
                            re = self.interner.get_entry(self.slots[recv].type_id)
                            if re is not None and re.tag == 'list' and re.data in _SCALAR_VIEW_TYPES:
                                cand_written.setdefault(recv, False)
                    elif k == 'store_place':
                        pl = kop.data.get('place')
                        if (pl is not None and len(pl.projections) == 1 and pl.projections[0].kind == 'index'
                                and pl.root >= 0 and self.slots[pl.projections[0].index].type_id == TYPE_INT):
                            pe = self.interner.get_entry(self.slots[pl.root].type_id)
                            rhs_slot = self.slots[kop.args[0]]
                            final_proj = pl.projections[0]
                            if (pe is not None and pe.tag == 'list' and pe.data in _SCALAR_VIEW_TYPES
                                    and final_proj.type_id in _SCALAR_VIEW_TYPES
                                    and rhs_slot.type_id == final_proj.type_id
                                    and rhs_slot.storage in ('boolean', 'integer', 'float')):
                                cand_written[pl.root] = True
            for lst in sorted(cand_written):
                if lst in elided_receiver_src:
                    continue
                safe = True
                for lb_id in in_loop:
                    for kop in by_id[lb_id].operations:
                        if kop.result == lst:
                            safe = False
                            break
                        pl = kop.data.get('place')
                        if pl is not None and pl.root == lst:
                            if kop.opcode == 'store_place' and len(pl.projections) == 1 and pl.projections[0].kind == 'index':
                                fp = pl.projections[0]
                                rs = self.slots[kop.args[0]]
                                if not (self.slots[fp.index].type_id == TYPE_INT
                                        and fp.type_id in _SCALAR_VIEW_TYPES
                                        and rs.type_id == fp.type_id
                                        and rs.storage in ('boolean', 'integer', 'float')):
                                    safe = False
                                    break
                            else:
                                safe = False
                                break
                        if any(kop.args[m] == lst for m in kop.moves):
                            safe = False
                            break
                        if lst in kop.args:
                            kc = kop.opcode
                            if kc != 'runtime':
                                safe = False
                                break
                            rn = kop.data.get('name', '')
                            if rn == 'wysna_index_get_owned_at':
                                if not (kop.args[0] == lst and kop.result is not None
                                        and self.slots[kop.result].type_id in _SCALAR_VIEW_TYPES
                                        and self.slots[kop.result].storage in ('boolean', 'integer', 'float')):
                                    safe = False
                                    break
                            elif rn != 'wysna_builtin_len':
                                safe = False
                                break
                    if not safe:
                        break
                if safe:
                    is_written = cand_written[lst]
                    hoisted_scalar_decls.append((header_bid, lst, is_written))
                    for p in entry_preds:
                        entry_scalar_inits.setdefault(p, []).append((header_bid, lst, is_written))
                    sfx = f'_{header_bid}_{lst}'
                    for lb_id in in_loop:
                        scalar_view_for[(lb_id, lst)] = sfx

        return {
            'hoisted_counters': hoisted_counters,
            'entry_inits': entry_inits,
            'borrowed_items': borrowed_items,
            'borrowed_readonly_slots': borrowed_readonly_slots,
            'borrowed_list_gets': borrowed_list_gets,
            'elided_receiver_src': elided_receiver_src,
            'elided_clone_ops': elided_clone_ops,
            'hoisted_scalar_decls': hoisted_scalar_decls,
            'entry_scalar_inits': entry_scalar_inits,
            'scalar_view_for': scalar_view_for,
            'unit_read': unit_read,
            'can_trap': can_trap,
        }

    def function(self, function):
        if getattr(function, 'is_async', False):
            self._sync_info = None
            return self._async_function(function)
        self.slots = {slot.id: slot for slot in self.module.globals}
        self.slots.update({slot.id: slot for slot in function.slots})
        info = self._analyze_sync_function(function)
        self._sync_info = info
        params = ', '.join(self.ctype(function.slots[index].type_id) + ' ' + self.name(index) for index in function.params) or 'void'
        lines = [f'static {self.ctype(function.return_type)} {function.name}({params}) {{']
        for name in ('group_cancelled', 'cancel_group'):
            if stdlib_declaration(function, 'async', name, 0):
                self._sync_info = None
                return lines + [f'    return wysna_{name}();', '}', '']
        if stdlib_declaration(function, 'async', '_run_task_group', 5):
            arguments = ', '.join(self.name(index) for index in function.params)
            self._sync_info = None
            return lines + [f'    return wysna_run_task_group({arguments});', '}', '']
        async_helper = self._async_runtime_helper(function)
        if async_helper is not None:
            p_names = [self.name(index) for index in function.params]
            if async_helper == 'wysna_async_spawn_handle' and len(p_names) == 1:
                if self.ctype(function.return_type) == 'WVal':
                    lines.append(f'    return wysna_int(wysna_async_spawn_handle({p_names[0]}));')
                else:
                    lines.append(f'    return wysna_async_spawn_handle({p_names[0]});')
                lines.extend(['}', ''])
                self._sync_info = None
                return lines
            if async_helper == 'wysna_spawn_take_option' and len(p_names) == 2 and self.ctype(function.return_type) == 'WVal':
                p0_slot = self.slots[function.params[0]]
                p0_boxed = p_names[0] if p0_slot.storage == 'value' else (
                    f'wysna_borrow_int({p_names[0]})' if p0_slot.type_id == TYPE_INT
                    else self.box_expression(p_names[0], p0_slot.type_id)
                )
                lines.append(f'    return wysna_spawn_take_option({p0_boxed}, {p_names[1]});')
                lines.extend(['}', ''])
                self._sync_info = None
                return lines
        parallel_helper = self._parallel_runtime_helper(function)
        if parallel_helper is not None and self.ctype(function.return_type) == 'WVal':
            p_names = [self.name(index) for index in function.params]
            if parallel_helper == 'wysna_parallel_batch':
                b_arg = f'wysna_as_int({p_names[1]})' if self.slots[function.params[1]].storage == 'value' else p_names[1]
                call = f'{parallel_helper}({p_names[0]}, {b_arg}, {p_names[2]})'
            else:
                call = f'{parallel_helper}({p_names[0]}, {p_names[1]})'
            if self.interner.get_entry(function.return_type).data == TYPE_U8:
                call = f'wysna_pack_u8_owned({call})'
            lines.append(f'    return {call};')
            lines.extend(['}', ''])
            self._sync_info = None
            return lines
        bytes_helper = self._bytes_runtime_helper(function)
        if bytes_helper is not None:
            p_names = [self.name(index) for index in function.params]
            int_arg = lambda idx: p_names[idx] if self.slots[function.params[idx]].storage != 'value' else f'wysna_as_int({p_names[idx]})'
            if bytes_helper == 'byte_len':
                expr = f'wysna_bytes_byte_len({p_names[0]})'
            elif bytes_helper == 'byte_at':
                expr = f'wysna_bytes_byte_at({p_names[0]}, {int_arg(1)})'
            elif bytes_helper == 'slice_bytes':
                expr = f'wysna_bytes_slice_bytes({p_names[0]}, {int_arg(1)}, {int_arg(2)})'
            elif bytes_helper == '_utf8_error_offset':
                expr = f'wysna_bytes_utf8_error_offset({p_names[0]})'
            else:
                expr = f'wysna_bytes_from_valid_utf8({p_names[0]})'
            if self.ctype(function.return_type) == 'WVal' and bytes_helper in ('byte_len', 'byte_at', '_utf8_error_offset'):
                expr = f'wysna_int({expr})'
            lines.append(f'    return {expr};')
            lines.extend(['}', ''])
            self._sync_info = None
            return lines
        math_helper = self._math_runtime_helper(function)
        if math_helper is not None:
            native_name, arity, is_bool = math_helper
            p_names = [self.name(index) for index in function.params]
            flt_arg = lambda idx: p_names[idx] if self.slots[function.params[idx]].storage != 'value' else f'wysna_as_float({p_names[idx]})'
            call_args = [flt_arg(0)] if arity == 1 else [flt_arg(0), flt_arg(1)]
            expr = f'{native_name}(' + ', '.join(call_args) + ')'
            if is_bool:
                expr = f'({expr} != 0)'
                if self.ctype(function.return_type) == 'WVal':
                    expr = f'wysna_bool({expr})'
            elif self.ctype(function.return_type) == 'WVal':
                expr = f'wysna_float({expr})'
            lines.append(f'    return {expr};')
            lines.extend(['}', ''])
            self._sync_info = None
            return lines
        native_stdlib = self._native_stdlib_helper(function)
        if native_stdlib is not None and self.ctype(function.return_type) == 'WVal':
            p_names = [self.name(index) for index in function.params]
            bool_arg = lambda idx: p_names[idx] if self.slots[function.params[idx]].storage != 'value' else f'wysna_as_bool({p_names[idx]})'
            expr = None
            if native_stdlib == 'base64_encode':
                expr = f'wysna_stdlib_base64_encode({p_names[0]}, {p_names[1]}, {bool_arg(2)})'
            else:
                err_name = self._stdlib_error_struct_name(function)
                if err_name is not None:
                    if native_stdlib == 'base64_decode':
                        expr = f'wysna_stdlib_base64_decode({p_names[0]}, {p_names[1]}, {bool_arg(2)}, {bool_arg(3)}, {quote(err_name)})'
                    elif native_stdlib == 'csv_parse':
                        expr = f'wysna_stdlib_csv_parse({p_names[0]}, {quote(err_name)})'
                    elif native_stdlib == 'parse_int':
                        expr = f'wysna_stdlib_parse_int({p_names[0]}, {quote(err_name)})'
            if expr is not None:
                lines.append(f'    return {expr};')
                lines.extend(['}', ''])
                self._sync_info = None
                return lines
        track_frame = function.name.startswith('wysna_fn_') and info['can_trap']
        unit_read = info['unit_read']
        elided_slots = info['elided_receiver_src']
        for slot in function.slots:
            if slot.parameter or slot.id in elided_slots:
                continue
            if slot.type_id == TYPE_UNIT and slot.id not in unit_read:
                continue
            type_ = {'value': 'WVal', 'predicate': 'bool', 'counter': 'int32_t', 'integer': 'int64_t', 'float': 'double', 'boolean': 'bool'}[slot.storage]
            if slot.type_id == TYPE_U8 and slot.storage == 'integer':
                type_ = 'uint8_t'
            initial = 'wysna_unit()' if slot.storage == 'value' else '0'
            lines.append(f'    {type_} {self.name(slot.id)} = {initial};')
        for counter in sorted(info['hoisted_counters']):
            lines.append(f'    WListBuf* _ibuf_{counter} = NULL;')
            lines.append(f'    int32_t _ilen_{counter} = 0;')
        for h_bid, lst_slot, _ in info['hoisted_scalar_decls']:
            lines.append(f'    WVal* _sdata_{h_bid}_{lst_slot} = NULL;')
            lines.append(f'    int32_t _slen_{h_bid}_{lst_slot} = 0;')
        back_edge_targets = {
            target
            for b in function.blocks
            for target in b.terminator.targets
            if target <= b.id
        }
        if back_edge_targets:
            lines.append('    const bool _w_step_quota = W_UNLIKELY(wysna_runtime_context.step_quota_gate >= 0);')
        if track_frame:
            fn_src = getattr(function, 'source', None)
            fn_file = getattr(fn_src, 'file', '') or '<unknown>'
            fn_line = int(getattr(fn_src, 'line', 0) or 0)
            lines.append(
                f'    wysna_runtime_push_frame({quote(self._display_fn_name(function.name))}, '
                f'{quote(fn_file)}, {fn_line});'
            )
        lines.append('    goto bb0;')
        last_source = None
        for block in function.blocks:
            lines.append(f'bb{block.id}:;')
            if block.id == 0:
                lines.append('    wysna_step_tick();')
            elif block.id in back_edge_targets:
                lines.append('    if (W_UNLIKELY(_w_step_quota)) wysna_step_tick_slow();')
            for operation in block.operations:
                emitted_lines = [line for line in self.operation(operation, block_id=block.id) if line]
                if not emitted_lines:
                    continue
                if self.emit_line_directives:
                    src = getattr(operation, 'source', None)
                    src_file = getattr(src, 'file', '') if src is not None else ''
                    src_line = int(getattr(src, 'line', 0) or 0) if src is not None else 0
                    if src_line > 0 and src_file and src_file != '<unknown>':
                        key = (src_file, src_line)
                        if key != last_source:
                            lines.append(f'#line {src_line} {quote(src_file)}')
                            last_source = key
                lines.extend('    ' + line for line in emitted_lines)
            term = block.terminator
            if term.kind == 'goto':
                for counter, iter_slot, test_src in info['entry_inits'].get(block.id, ()):
                    lines.append(
                        f'    _ibuf_{counter} = wysna_list_iter_begin_at('
                        f'{self.value(iter_slot)}, {quote(test_src.file)}, {test_src.line}, {test_src.col});'
                    )
                    lines.append(f'    _ilen_{counter} = _ibuf_{counter}->len;')
                for h_bid, lst_slot, is_written in info['entry_scalar_inits'].get(block.id, ()):
                    view_fn = 'wysna_list_scalar_rw_view' if is_written else 'wysna_list_scalar_ro_view'
                    lines.append(
                        f'    {{ WListScalarView _sv = {view_fn}({self.value(lst_slot)}); '
                        f'_sdata_{h_bid}_{lst_slot} = _sv.data; _slen_{h_bid}_{lst_slot} = _sv.len; }}'
                    )
                lines.append(f'    goto bb{term.targets[0]};')
            elif term.kind == 'branch':
                slot = self.slots[term.value]
                condition = self.scalar(term.value)
                lines.append(f'    if ({condition}) goto bb{term.targets[0]}; else goto bb{term.targets[1]};')
            elif term.kind == 'return':
                slot = self.slots[term.value]
                if slot.storage == 'value':
                    expression = f'wysna_move(&{self.name(term.value)})'
                else:
                    expression = self.name(term.value)
                if track_frame:
                    lines.append('    wysna_runtime_pop_frame();')
                lines.append(f'    return {expression};')
            else:
                lines.append('    wysna_runtime_fail("W9999", "Unreachable MIR block executed");')
                default_ret = 'wysna_unit()' if self.ctype(function.return_type) == 'WVal' else '0'
                lines.append(f'    return {default_ret};')
        lines.extend(['}', ''])
        self._sync_info = None
        return lines

    def _emit_coro_assign_from_wval(self, lines, dest_slot_id, wval_var, indent='    '):
        slot = self.slots[dest_slot_id]
        dname = self.name(dest_slot_id)
        if slot.storage == 'value':
            lines.append(f'{indent}wysna_release({dname}); {dname} = {wval_var}; {wval_var} = wysna_unit();')
        elif slot.type_id == TYPE_INT:
            cast = '(int32_t)' if slot.storage == 'counter' else ''
            lines.append(f'{indent}{dname} = {cast}wysna_consume_int({wval_var}); {wval_var} = wysna_unit();')
        elif slot.type_id == TYPE_FLOAT:
            lines.append(f'{indent}{dname} = wysna_as_float({wval_var}); wysna_release({wval_var}); {wval_var} = wysna_unit();')
        elif slot.type_id == TYPE_BOOL:
            lines.append(f'{indent}{dname} = wysna_as_bool({wval_var}); wysna_release({wval_var}); {wval_var} = wysna_unit();')

    def _emit_coro_flush_slots(self, lines, function, indent='        '):
        for slot in function.slots:
            sname = self.name(slot.id)
            if slot.storage == 'value':
                lines.append(f'{indent}_frame_slots[{slot.id}] = wysna_move(&{sname});')
            elif slot.type_id == TYPE_INT:
                lines.append(f'{indent}_frame_slots[{slot.id}] = wysna_int((int64_t){sname});')
            elif slot.type_id == TYPE_FLOAT:
                lines.append(f'{indent}_frame_slots[{slot.id}] = wysna_float({sname});')
            elif slot.type_id == TYPE_BOOL:
                lines.append(f'{indent}_frame_slots[{slot.id}] = wysna_bool({sname});')

    def _async_function(self, function):
        self.slots = {slot.id: slot for slot in self.module.globals}
        self.slots.update({slot.id: slot for slot in function.slots})
        plan = build_cps_plan(function)
        step_name = f'wysna_coro_step_{function.name}'
        lines = [
            f'static WVal {step_name}(WVal* _frame_slots, int64_t _slot_count, int64_t* _frame_state, WVal _resume_val, bool _has_resume, WVal* _out_await_box, int64_t* _out_await_handle, int32_t* _out_status) {{',
            '    (void)_slot_count;',
            '    (void)_has_resume;',
            '    (void)_out_await_box;',
            '    (void)_out_await_handle;',
        ]
        if not function.slots:
            lines.append('    (void)_frame_slots;')
        for slot in function.slots:
            sname = self.name(slot.id)
            if slot.storage == 'value':
                lines.append(f'    WVal {sname} = _frame_slots[{slot.id}]; _frame_slots[{slot.id}] = wysna_unit();')
            elif slot.type_id == TYPE_INT:
                ctype = 'int32_t' if slot.storage == 'counter' else 'int64_t'
                lines.append(f'    {ctype} {sname} = (wysna_tag(_frame_slots[{slot.id}]) == W_INT) ? ({ctype})wysna_as_int(_frame_slots[{slot.id}]) : 0;')
                lines.append(f'    _frame_slots[{slot.id}] = wysna_unit();')
            elif slot.type_id == TYPE_FLOAT:
                lines.append(f'    double {sname} = (wysna_tag(_frame_slots[{slot.id}]) == W_FLOAT) ? wysna_as_float(_frame_slots[{slot.id}]) : 0.0;')
                lines.append(f'    _frame_slots[{slot.id}] = wysna_unit();')
            elif slot.type_id == TYPE_BOOL:
                lines.append(f'    bool {sname} = (wysna_tag(_frame_slots[{slot.id}]) == W_BOOL) ? wysna_as_bool(_frame_slots[{slot.id}]) : false;')
                lines.append(f'    _frame_slots[{slot.id}] = wysna_unit();')

        lines.append('    switch (*_frame_state) {')
        lines.append('        case 0: goto bb0;')
        for sp in plan.suspend_points:
            lines.append(f'        case {sp.state_id}: goto {sp.resume_label};')
        lines.append('        default: *_out_status = WYSNA_CORO_DONE; wysna_release(_resume_val); return wysna_unit();')
        lines.append('    }')

        for seg in plan.segments:
            lines.append(f'{seg.label}:;')
            if seg.loop_head:
                lines.append('    wysna_step_tick();')
            for op in seg.operations:
                lines.extend('    ' + line for line in self.operation(op))
            if seg.suspend is not None:
                sp = seg.suspend
                arg_expr = self.value(sp.await_arg, move=True)
                lines.append('    {')
                lines.append(f'        WVal _aw_box_{sp.state_id} = {arg_expr};')
                lines.append(f'        int64_t _aw_handle_{sp.state_id} = 0;')
                lines.append(f'        WVal _aw_imm_{sp.state_id} = wysna_unit();')
                lines.append(f'        if (wysna_coro_try_resolve_await(&_aw_box_{sp.state_id}, &_aw_handle_{sp.state_id}, &_aw_imm_{sp.state_id})) {{')
                self._emit_coro_assign_from_wval(lines, sp.await_res, f'_aw_imm_{sp.state_id}', indent='            ')
                lines.append(f'            goto {sp.continue_label};')
                lines.append('        }')
                lines.append(f'        *_frame_state = {sp.state_id};')
                lines.append(f'        *_out_await_box = _aw_box_{sp.state_id};')
                lines.append(f'        *_out_await_handle = _aw_handle_{sp.state_id};')
                lines.append('        *_out_status = WYSNA_CORO_SUSPENDED;')
                self._emit_coro_flush_slots(lines, function, indent='        ')
                lines.append('        wysna_release(_resume_val);')
                lines.append('        return wysna_unit();')
                lines.append('    }')
                lines.append(f'{sp.resume_label}:;')
                self._emit_coro_assign_from_wval(lines, sp.await_res, '_resume_val', indent='    ')
                lines.append(f'    goto {sp.continue_label};')
            else:
                term = seg.terminator
                if term.kind == 'goto':
                    lines.append(f'    goto bb{term.targets[0]};')
                elif term.kind == 'branch':
                    condition = self.scalar(term.value)
                    lines.append(f'    if ({condition}) goto bb{term.targets[0]}; else goto bb{term.targets[1]};')
                elif term.kind == 'return':
                    rslot = self.slots[term.value]
                    if rslot.storage == 'value':
                        ret_expr = f'wysna_clone({self.name(term.value)})' if rslot.parameter else f'wysna_move(&{self.name(term.value)})'
                    else:
                        ret_expr = self.box_expression(self.name(term.value), rslot.type_id)
                    lines.append('    {')
                    lines.append(f'        WVal _coro_ret = {ret_expr};')
                    for s in function.slots:
                        if s.storage == 'value':
                            lines.append(f'        wysna_release({self.name(s.id)}); {self.name(s.id)} = wysna_unit();')
                    lines.append('        wysna_release(_resume_val);')
                    lines.append('        *_out_status = WYSNA_CORO_DONE;')
                    lines.append('        return _coro_ret;')
                    lines.append('    }')
                else:
                    for s in function.slots:
                        if s.storage == 'value':
                            lines.append(f'    wysna_release({self.name(s.id)}); {self.name(s.id)} = wysna_unit();')
                    lines.append('    wysna_release(_resume_val);')
                    lines.append('    wysna_runtime_fail("W9999", "Unreachable MIR block executed");')
                    lines.append('    *_out_status = WYSNA_CORO_DONE;')
                    lines.append('    return wysna_unit();')

        lines.append('    *_out_status = WYSNA_CORO_DONE;')
        lines.append('    wysna_release(_resume_val);')
        lines.append('    return wysna_unit();')
        lines.extend(['}', ''])

        params = ', '.join(self.ctype(function.slots[index].type_id) + ' ' + self.name(index) for index in function.params) or 'void'
        lines.append(f'static {self.ctype(function.return_type)} {function.name}({params}) {{')
        slot_count = len(function.slots)
        if function.params:
            p_count = len(function.params)
            lines.append(f'    int64_t _p_idx[{p_count}];')
            lines.append(f'    WVal _p_vals[{p_count}];')
            for i, p_id in enumerate(function.params):
                pslot = self.slots[p_id]
                lines.append(f'    _p_idx[{i}] = {p_id};')
                if pslot.storage == 'value':
                    lines.append(f'    _p_vals[{i}] = {self.name(p_id)};')
                else:
                    lines.append(f'    _p_vals[{i}] = {self.box_expression(self.name(p_id), pslot.type_id)};')
            lines.append(f'    return wysna_coro_spawn({step_name}, {slot_count}, {p_count}, _p_idx, _p_vals);')
        else:
            lines.append(f'    return wysna_coro_spawn({step_name}, {slot_count}, 0, NULL, NULL);')
        lines.extend(['}', ''])
        return lines

    def write(self, destination, value, boxed=True, consume=False):
        slot = self.slots[destination]
        if slot.type_id == TYPE_UNIT and self._sync_info is not None:
            if value == 'wysna_unit()':
                return ''
            return f'(void)({value});'
        name = self.name(destination)
        if slot.storage == 'value':
            return f'wysna_assign(&{name}, {value});'
        if boxed:
            value = self.unbox_expression(value, slot.type_id, consume=consume)
        return f'{name} = {value};'

    def _emit_op_write(self, destination, value, boxed=True, consume=False):
        line = self.write(destination, value, boxed=boxed, consume=consume)
        return [line] if line else []

    def place(self, place, source):
        reference = '&' + self.name(place.root)
        for projection in place.projections:
            if projection.kind == 'field':
                reference = f'wysna_field_ref_at({reference}, {projection.index})'
            else:
                location = projection.source
                reference = f'wysna_index_ref_at({reference}, {self.value(projection.index)}, {quote(location.file)}, {location.line}, {location.col})'
        return reference

    def operation(self, operation, block_id=None):
        kind, data = operation.opcode, operation.data
        eff_args = operation.args
        if self._sync_info is not None and kind != 'release':
            elided = self._sync_info['elided_receiver_src']
            if any(a in elided for a in operation.args):
                eff_args = tuple(elided.get(a, a) for a in operation.args)
        args = [self.value(index, move=position in operation.moves) for position, index in enumerate(eff_args)]
        result = operation.result
        source = operation.source
        if kind == 'const':
            value = data['value']
            slot = self.slots[result]
            if slot.storage == 'predicate':
                expression = str(bool(value)).lower()
            elif value is None:
                if slot.type_id == TYPE_UNIT and self._sync_info is not None:
                    return []
                if slot.type_id == TYPE_U8:
                    return [self.write(result, '0', boxed=False)]
                expression = 'wysna_unit()' if slot.type_id == TYPE_UNIT or data.get('placeholder') else 'wysna_none()'
            elif isinstance(value, bool):
                if slot.storage == 'boolean':
                    return [self.write(result, str(value).lower(), boxed=False)]
                expression = 'wysna_bool(' + str(value).lower() + ')'
            elif isinstance(value, int):
                number = '(-9223372036854775807LL - 1LL)' if value == -9223372036854775808 else str(value) + 'LL'
                if slot.storage in ('integer', 'counter'):
                    return [self.write(result, number, boxed=False)]
                expression = 'wysna_int(' + number + ')'
            elif isinstance(value, float):
                literal = repr(value) if math.isfinite(value) else 'NAN' if math.isnan(value) else 'INFINITY' if value > 0 else '-INFINITY'
                if slot.storage == 'float':
                    return [self.write(result, literal, boxed=False)]
                expression = 'wysna_float(' + literal + ')'
            else:
                utf8_len = len(value.encode('utf-8'))
                if utf8_len > 6:
                    literal = f'_literal_{self.literal_counter}'
                    self.literal_counter += 1
                    expression = f'wysna_literal_str_n(&{literal}, {quote(value)}, {utf8_len})'
                    return [f'static WStringLiteral {literal} = {{0}};', self.write(result, expression)]
                expression = f'wysna_str_n({quote(value)}, {utf8_len})'
            return [self.write(result, expression, boxed=self.slots[result].storage != 'predicate')]
        if kind in ('clone', 'narrow'):
            if kind == 'clone' and self._sync_info is not None and result in self._sync_info['elided_receiver_src']:
                return []
            if kind == 'clone' and self._sync_info is not None and self.slots[result].type_id == TYPE_UNIT and self.slots[eff_args[0]].type_id == TYPE_UNIT:
                return []
            if self.slots[result].storage != 'value' and self.slots[eff_args[0]].storage != 'value':
                return [self.write(result, self.name(eff_args[0]), boxed=False)]
            value = args[0] if self.slots[result].storage != 'value' else f'wysna_clone({args[0]})'
            return [self.write(result, value)]
        if kind == 'store':
            if self._sync_info is not None and self.slots[result].type_id == TYPE_UNIT and self.slots[eff_args[0]].type_id == TYPE_UNIT:
                return []
            if (self._sync_info is not None and result in self._sync_info['borrowed_list_gets']
                    and eff_args[0] in self._sync_info['borrowed_list_gets']):
                return [f'{self.name(result)} = {self.name(eff_args[0])};']
            if self.slots[result].storage != 'value' and self.slots[eff_args[0]].storage != 'value':
                return [self.write(result, self.name(eff_args[0]), boxed=False)]
            if data.get('scalar'):
                return [self.write(result, self.scalar(eff_args[0]), boxed=False)]
            moved_box = 0 in operation.moves and self.slots[eff_args[0]].storage == 'value'
            return [self.write(result, args[0], consume=moved_box)]
        if kind == 'release':
            arg_id = operation.args[0]
            if self._sync_info is not None:
                if (self.slots[arg_id].type_id == TYPE_UNIT
                        or arg_id in self._sync_info['borrowed_items']
                        or arg_id in self._sync_info['borrowed_readonly_slots']
                        or arg_id in self._sync_info['borrowed_list_gets']
                        or arg_id in self._sync_info['elided_receiver_src']):
                    return []
            name = self.name(arg_id)
            return [f'wysna_release({name}); {name} = wysna_unit();']
        if kind in ('runtime', 'call'):
            name = data['name']
            if kind == 'call':
                arguments, returned, boxed = self.abi_call(name, args, arg_ids=eff_args)
                return [self.write(result, name + '(' + ', '.join(arguments) + ')', boxed=boxed, consume=boxed)]
            if kind == 'runtime':
                if name in ('wysna_add', 'wysna_sub', 'wysna_mul') and len(eff_args) == 2:
                    t0 = self.slots[eff_args[0]].type_id
                    t1 = self.slots[eff_args[1]].type_id
                    left = self.scalar(eff_args[0])
                    right = self.scalar(eff_args[1])
                    op = {'wysna_add': ' + ', 'wysna_sub': ' - ', 'wysna_mul': ' * '}[name]
                    if t0 == TYPE_INT and t1 == TYPE_INT:
                        return [self.write(result, f'(int64_t)((uint64_t){left}{op}(uint64_t){right})', boxed=False)]
                    if t0 == TYPE_FLOAT and t1 == TYPE_FLOAT:
                        return [self.write(result, f'{left}{op}{right}', boxed=False)]
                elif name in ('wysna_div_at', 'wysna_mod_at') and len(eff_args) == 2:
                    t0 = self.slots[eff_args[0]].type_id
                    t1 = self.slots[eff_args[1]].type_id
                    if t0 == TYPE_INT and t1 == TYPE_INT:
                        left = self.scalar(eff_args[0])
                        right = self.scalar(eff_args[1])
                        helper = 'wysna_div_i64_at' if name == 'wysna_div_at' else 'wysna_mod_i64_at'
                        return [self.write(result, f'{helper}({left}, {right}, {quote(source.file)}, {source.line}, {source.col})', boxed=False)]
                    if name == 'wysna_div_at' and t0 == TYPE_FLOAT and t1 == TYPE_FLOAT:
                        left = self.scalar(eff_args[0])
                        right = self.scalar(eff_args[1])
                        return [self.write(result, f'wysna_div_f64_at({left}, {right}, {quote(source.file)}, {source.line}, {source.col})', boxed=False)]
                elif name == 'wysna_neg' and len(eff_args) == 1:
                    t0 = self.slots[eff_args[0]].type_id
                    operand = self.scalar(eff_args[0])
                    if t0 == TYPE_INT:
                        return [self.write(result, f'(int64_t)(0ULL - (uint64_t){operand})', boxed=False)]
                    if t0 == TYPE_FLOAT:
                        return [self.write(result, f'-{operand}', boxed=False)]
                elif name == 'wysna_not' and len(eff_args) == 1:
                    t0 = self.slots[eff_args[0]].type_id
                    operand = self.scalar(eff_args[0])
                    if t0 == TYPE_BOOL:
                        return [self.write(result, f'!{operand}', boxed=False)]
                elif name in ('wysna_lt', 'wysna_le', 'wysna_gt', 'wysna_ge') and len(eff_args) == 2:
                    t0 = self.slots[eff_args[0]].type_id
                    t1 = self.slots[eff_args[1]].type_id
                    if (t0 == TYPE_INT and t1 == TYPE_INT) or (t0 == TYPE_FLOAT and t1 == TYPE_FLOAT):
                        left = self.scalar(eff_args[0])
                        right = self.scalar(eff_args[1])
                        op = {'wysna_lt': ' < ', 'wysna_le': ' <= ', 'wysna_gt': ' > ', 'wysna_ge': ' >= '}[name]
                        return [self.write(result, f'{left}{op}{right}', boxed=False)]
                elif name in ('wysna_equal', 'wysna_not_equal') and len(eff_args) == 2:
                    t0 = self.slots[eff_args[0]].type_id
                    t1 = self.slots[eff_args[1]].type_id
                    if ((t0 == TYPE_INT and t1 == TYPE_INT) or
                        (t0 == TYPE_FLOAT and t1 == TYPE_FLOAT) or
                        (t0 == TYPE_BOOL and t1 == TYPE_BOOL)):
                        left = self.scalar(eff_args[0])
                        right = self.scalar(eff_args[1])
                        op = ' == ' if name == 'wysna_equal' else ' != '
                        return [self.write(result, f'{left}{op}{right}', boxed=False)]
                elif (name in ('wysna_index_get_at', 'wysna_index_get_owned_at', 'wysna_index_get', 'wysna_index_get_owned')
                      and data.get('source')
                      and len(eff_args) == 2):
                    recv_entry = self.interner.get_entry(self.slots[eff_args[0]].type_id)
                    idx_slot_type = self.slots[eff_args[1]].type_id
                    res_storage = self.slots[result].storage
                    if recv_entry is not None and idx_slot_type == TYPE_INT:
                        if res_storage in ('integer', 'float', 'boolean') and (
                            recv_entry.tag == 'list' or (recv_entry.tag == 'dict' and recv_entry.data and recv_entry.data[0] == TYPE_INT)
                        ):
                            idx_expr = self.scalar(eff_args[1])
                            suffix = {
                                'integer': 'int_at',
                                'float': 'float_at',
                                'boolean': 'bool_at',
                            }[res_storage]
                            if (recv_entry.tag == 'list' and block_id is not None and self._sync_info is not None
                                    and (block_id, eff_args[0]) in self._sync_info['scalar_view_for']):
                                sfx = self._sync_info['scalar_view_for'][(block_id, eff_args[0])]
                                return [self.write(result, f'wysna_sdata_get_{suffix}(_sdata{sfx}, _slen{sfx}, {args[0]}, {idx_expr}, {quote(source.file)}, {source.line}, {source.col})', boxed=False)]
                            prefix = 'wysna_list_get_' if recv_entry.tag == 'list' else 'wysna_dict_get_'
                            return [self.write(result, f'{prefix}{suffix}({args[0]}, {idx_expr}, {quote(source.file)}, {source.line}, {source.col})', boxed=False)]
                        if recv_entry.tag == 'list':
                            idx_expr = self.scalar(eff_args[1])
                            if self._sync_info is not None and result in self._sync_info['borrowed_list_gets']:
                                return [f'{self.name(result)} = wysna_list_get_borrowed_at({args[0]}, {idx_expr}, {quote(source.file)}, {source.line}, {source.col});']
                            return [self.write(result, f'wysna_list_get_owned_at({args[0]}, {idx_expr}, {quote(source.file)}, {source.line}, {source.col})', consume=True)]
                elif name == 'wysna_builtin_len' and len(eff_args) == 1 and self.slots[result].storage != 'value':
                    arg_tag = self.interner.get_entry(self.slots[eff_args[0]].type_id).tag
                    len_helper = {'list': 'wysna_list_len_i64', 'dict': 'wysna_dict_len_i64', 'tuple': 'wysna_tuple_len_i64'}.get(arg_tag)
                    if len_helper is not None:
                        return [self.write(result, f'{len_helper}({args[0]})', boxed=False)]
                elif name in ('wysna_unwrap_ok', 'wysna_unwrap_err', 'wysna_unwrap_optional') and len(eff_args) == 1:
                    res_slot = self.slots[result]
                    if res_slot.storage in ('integer', 'float', 'boolean') and res_slot.type_id in (TYPE_INT, TYPE_FLOAT, TYPE_BOOL):
                        peek_fn = {'wysna_unwrap_ok': 'wysna_peek_ok', 'wysna_unwrap_err': 'wysna_peek_err', 'wysna_unwrap_optional': 'wysna_peek_optional'}[name]
                        return [self.write(result, self.unbox_expression(f'{peek_fn}({args[0]})', res_slot.type_id), boxed=False)]
                    if name == 'wysna_unwrap_optional' and self._sync_info is not None and result in self._sync_info['borrowed_readonly_slots']:
                        return [f'{self.name(result)} = wysna_peek_optional({args[0]});']
                elif name == 'wysna_contains' and len(eff_args) == 2 and self.slots[result].storage != 'value':
                    c_entry = self.interner.get_entry(self.slots[eff_args[0]].type_id)
                    if c_entry is not None and c_entry.tag == 'dict' and self.slots[eff_args[1]].type_id == TYPE_INT:
                        return [self.write(result, f'wysna_dict_contains_i64({args[0]}, {self.scalar(eff_args[1])})', boxed=False)]
            if name in ('wysna_builtin_print', 'wysna_builtin_eprint'):
                args = [str(len(args)), self.array(args)]
            elif name in ('wysna_enum', 'wysna_enum_payload'):
                args = [quote(data['enum']), quote(data['variant'])] + args
            elif name == 'wysna_wrap_result':
                args += [quote(data['error_type'])]
            elif name == 'wysna_make_range':
                args += [str(data['inclusive']).lower()]
            if data.get('source'):
                args += [quote(source.file), str(source.line), str(source.col)]
            if name == 'wysna_enum':
                return ['{ static WEnumBuf _enum_lit = {0}; ' + self.write(result, 'wysna_enum_literal(&_enum_lit, ' + ', '.join(args) + ')', consume=True) + ' }']
            return [self.write(result, name + '(' + ', '.join(args) + ')', consume=True)]
        if kind in ('virtual', 'indirect'):
            rest = args[1:]
            prefix = [args[0]] + ([str(data['slot'])] if kind == 'virtual' else [])
            name = 'wysna_virtual_call' if kind == 'virtual' else 'wysna_call'
            return [self.write(result, name + '(' + ', '.join(prefix + [str(len(rest)), self.array(rest)]) + ')', consume=True)]
        if kind == 'construct':
            category = data['kind']
            if category in ('struct', 'object'):
                layout_id = data['layout']
                layout = self.layouts[layout_id]
                keys = self.layout_key_symbols.get(layout_id, 'NULL')
                call = f'wysna_make_{category}_static({quote(layout.name)}, {len(args)}, {keys}, {self.array(args)})'
            elif category == 'dict':
                call = f'wysna_make_dict({len(args) // 2}, {self.array(args[::2])}, {self.array(args[1::2])})'
            elif category == 'list' and self.interner.get_entry(self.slots[result].type_id).data == TYPE_U8:
                call = f'wysna_make_u8_list({len(args)}, {self.array(args)})'
            else:
                call = f'wysna_make_{category}({len(args)}, {self.array(args)})'
            return [self.write(result, call)]
        if kind == 'set_vtable':
            return [f'wysna_set_vtable({args[0]}, &wysna_vtable_{data["class"]});']
        if kind == 'load_field':
            value = f'wysna_field_get_at({args[0]}, {data["index"]})'
            if self.slots[result].storage == 'value':
                if self._sync_info is not None and result in self._sync_info['borrowed_readonly_slots']:
                    return [f'{self.name(result)} = {value};']
                value = f'wysna_clone({value})'
            return [self.write(result, value)]
        if kind == 'tuple_get':
            value = (f'wysna_tuple_get_owned_at({args[0]}, {data["index"]}, '
                     f'{quote(source.file)}, {source.line}, {source.col})')
            return [self.write(result, value, consume=True)]
        if kind == 'store_place':
            place = data['place']
            if not place.projections:
                if self._sync_info is not None and place.root >= 0 and self.slots[place.root].type_id == TYPE_UNIT and self.slots[operation.args[0]].type_id == TYPE_UNIT:
                    return []
                if self.slots[place.root].storage != 'value':
                    if self.slots[operation.args[0]].storage != 'value':
                        return [self.write(place.root, self.name(operation.args[0]), boxed=False)]
                    moved_box = 0 in operation.moves
                    return [self.write(place.root, args[0], consume=moved_box)]
            if place.projections:
                final = place.projections[-1]
                if final.kind == 'index' and final.type_id == TYPE_U8:
                    reference = self.place(Place(place.root, place.projections[:-1]), source)
                    location = final.source
                    return [f'wysna_index_store_at({reference}, {self.value(final.index)}, {args[0]}, '
                            f'{quote(location.file)}, {location.line}, {location.col});']
                if final.kind == 'index' and self.slots[final.index].type_id == TYPE_INT:
                    parent_tid = place.projections[-2].type_id if len(place.projections) >= 2 else self.slots[place.root].type_id
                    parent_entry = self.interner.get_entry(parent_tid)
                    reference = self.place(Place(place.root, place.projections[:-1]), source)
                    location = final.source
                    if parent_entry is not None and parent_entry.tag == 'list':
                        rhs_id = eff_args[0]
                        rhs_slot = self.slots[rhs_id]
                        sfx = (
                            self._sync_info['scalar_view_for'].get((block_id, place.root))
                            if len(place.projections) == 1 and block_id is not None and self._sync_info is not None
                            else None
                        )
                        idx_expr = self.scalar(final.index)
                        loc_args = f'{quote(location.file)}, {location.line}, {location.col}'
                        if final.type_id == TYPE_FLOAT and rhs_slot.type_id == TYPE_FLOAT and rhs_slot.storage == 'float':
                            rhs_expr = self.scalar(rhs_id)
                            if sfx is not None:
                                return [
                                    f'if (W_LIKELY(_sdata{sfx} && (uint64_t)({idx_expr}) < (uint64_t)_slen{sfx})) '
                                    f'{{ _sdata{sfx}[(int32_t)({idx_expr})] = wysna_float({rhs_expr}); }} '
                                    f'else {{ WListScalarView _sv = wysna_list_set_float_slow_view({reference}, {idx_expr}, {rhs_expr}, {loc_args}); '
                                    f'_sdata{sfx} = _sv.data; _slen{sfx} = _sv.len; }}'
                                ]
                            return [f'wysna_list_set_float_at({reference}, {idx_expr}, {rhs_expr}, {loc_args});']
                        if final.type_id == TYPE_INT and rhs_slot.type_id == TYPE_INT and rhs_slot.storage == 'integer':
                            rhs_expr = self.scalar(rhs_id)
                            if sfx is not None:
                                return [
                                    f'if (W_LIKELY(_sdata{sfx} && (uint64_t)({idx_expr}) < (uint64_t)_slen{sfx} && wysna_int_fits_48({rhs_expr}))) '
                                    f'{{ _sdata{sfx}[(int32_t)({idx_expr})] = wysna_int_inline({rhs_expr}); }} '
                                    f'else {{ WListScalarView _sv = wysna_list_set_int_slow_view({reference}, {idx_expr}, {rhs_expr}, {loc_args}); '
                                    f'_sdata{sfx} = _sv.data; _slen{sfx} = _sv.len; }}'
                                ]
                            return [f'wysna_list_set_int_at({reference}, {idx_expr}, {rhs_expr}, {loc_args});']
                        if final.type_id == TYPE_BOOL and rhs_slot.type_id == TYPE_BOOL and rhs_slot.storage == 'boolean':
                            rhs_expr = self.scalar(rhs_id)
                            if sfx is not None:
                                return [
                                    f'if (W_LIKELY(_sdata{sfx} && (uint64_t)({idx_expr}) < (uint64_t)_slen{sfx})) '
                                    f'{{ _sdata{sfx}[(int32_t)({idx_expr})] = wysna_bool({rhs_expr}); }} '
                                    f'else {{ WListScalarView _sv = wysna_list_set_bool_slow_view({reference}, {idx_expr}, {rhs_expr}, {loc_args}); '
                                    f'_sdata{sfx} = _sv.data; _slen{sfx} = _sv.len; }}'
                                ]
                            return [f'wysna_list_set_bool_at({reference}, {idx_expr}, {rhs_expr}, {loc_args});']
                        return [f'wysna_list_set_at({reference}, {idx_expr}, {args[0]}, {loc_args});']
                    if parent_entry is not None and parent_entry.tag == 'dict' and parent_entry.data[0] == TYPE_INT:
                        return [f'wysna_dict_set_i64_at({reference}, {self.scalar(final.index)}, {args[0]}, '
                                f'{quote(location.file)}, {location.line}, {location.col});']
                if len(place.projections) == 1 and final.kind == 'field' and place.root >= 0:
                    owner_entry = self.interner.get_entry(final.owner_type)
                    if owner_entry is not None and owner_entry.tag == 'class':
                        recv_id = (
                            self._sync_info['elided_receiver_src'].get(place.root, place.root)
                            if self._sync_info is not None else place.root
                        )
                        recv_name = self.name(recv_id)
                        rhs_id = eff_args[0]
                        rhs_slot = self.slots[rhs_id]
                        if final.type_id == TYPE_FLOAT and rhs_slot.type_id == TYPE_FLOAT and rhs_slot.storage == 'float':
                            return [f'wysna_obj_field_set_float_at({recv_name}, {final.index}, {self.scalar(rhs_id)});']
                        if final.type_id == TYPE_INT and rhs_slot.type_id == TYPE_INT and rhs_slot.storage == 'integer':
                            return [f'wysna_obj_field_set_int_at({recv_name}, {final.index}, {self.scalar(rhs_id)});']
                        if final.type_id == TYPE_BOOL and rhs_slot.type_id == TYPE_BOOL and rhs_slot.storage == 'boolean':
                            return [f'wysna_obj_field_set_bool_at({recv_name}, {final.index}, {self.scalar(rhs_id)});']
                        return [f'wysna_obj_field_set_val_at({recv_name}, {final.index}, {args[0]});']
            return [f'wysna_assign({self.place(place, source)}, {args[0]});']
        if kind == 'mutate':
            place = data['place']
            reference = self.place(place, source)
            method = data['method']
            target_tid = place.projections[-1].type_id if place.projections else self.slots[place.root].type_id
            prefix = 'wysna_dict' if self.interner.get_entry(target_tid).tag == 'dict' else 'wysna_list'
            if prefix == 'wysna_list' and method == 'pop':
                call = f'wysna_list_pop_at({reference}, {quote(source.file)}, {source.line}, {source.col})'
            else:
                call = f'{prefix}_{method}(' + ', '.join([reference] + args) + ')'
            return [self.write(result, call, consume=True)]
        if kind == 'function':
            environment = args[0] if args else 'wysna_unit()'
            return [self.write(result, f'wysna_function_new(wysna_adapter_{data["name"]}, {environment})')]
        if kind == 'counter':
            return [self.write(result, '0', boxed=False)]
        if kind == 'increment':
            return [self.write(result, self.name(operation.args[0]) + ' + 1', boxed=False)]
        if kind == 'range_count':
            return [self.write(result, f'wysna_range_count_i64({self.scalar(operation.args[0])}, {self.scalar(operation.args[1])}, {str(data["inclusive"]).lower()})', boxed=False)]
        if kind == 'iterate_test':
            if not data['range'] and self._sync_info is not None and operation.args[0] in self._sync_info['hoisted_counters']:
                return [self.write(result, self.name(operation.args[0]) + f' < _ilen_{operation.args[0]}', boxed=False)]
            bound = self.name(operation.args[1]) if data['range'] else (
                f'wysna_list_iteration_length_at({args[1]}, {quote(source.file)}, {source.line}, {source.col})')
            return [self.write(result, self.name(operation.args[0]) + ' < ' + bound, boxed=False)]
        if kind == 'iterate_value':
            index = self.name(operation.args[1])
            if data['range']:
                start_slot = self.slots[operation.args[0]]
                start_name = self.name(operation.args[0])
                start_val = start_name if start_slot.storage != 'value' else f'wysna_as_int({start_name})'
                if self.slots[result].storage != 'value':
                    return [self.write(result, f'{start_val} + (int64_t){index}', boxed=False)]
                return [self.write(result, f'wysna_int({start_val} + (int64_t){index})', boxed=False)]
            res_slot = self.slots[result]
            res_storage = res_slot.storage
            if self._sync_info is not None and operation.args[1] in self._sync_info['hoisted_counters']:
                loaded = f'wysna_list_load(_ibuf_{operation.args[1]}, {index})'
                if res_storage in ('integer', 'float', 'boolean'):
                    return [self.write(result, self.unbox_expression(loaded, res_slot.type_id), boxed=False)]
                if result in self._sync_info['borrowed_items']:
                    return [f'{self.name(result)} = {loaded};']
                return [self.write(result, f'wysna_clone({loaded})', consume=True)]
            if res_storage in ('integer', 'float', 'boolean'):
                iter_helper = {
                    'integer': 'wysna_list_iteration_get_int_at',
                    'float': 'wysna_list_iteration_get_float_at',
                    'boolean': 'wysna_list_iteration_get_bool_at',
                }[res_storage]
                return [self.write(result, f'{iter_helper}({args[0]}, {index}, {quote(source.file)}, {source.line}, {source.col})', boxed=False)]
            value = f'wysna_list_iteration_get_owned_at({args[0]}, {index}, {quote(source.file)}, {source.line}, {source.col})'
            return [self.write(result, value, consume=True)]
        if kind == 'test':
            test = data['kind']
            value = '(' + args[0] + ')'
            if test == 'truth':
                condition = self.scalar(operation.args[0])
            elif test == 'equal':
                condition = 'wysna_eq(' + ', '.join(args) + ')'
            elif test == 'none':
                condition = f'wysna_is_none({value})'
            elif test == 'err':
                condition = f'wysna_is_err({value})'
            elif test == 'failed':
                condition = f'(wysna_is_err({value}) || wysna_is_none({value}))'
            elif test == 'tuple':
                condition = f'wysna_is_tuple_len({value}, {data["length"]})'
            elif test == 'error_type':
                condition = f'wysna_value_is_error_type({value}, {quote(data["type_kind"])}, {quote(data["name"])})'
            elif test == 'variant':
                name, variant = data['enum'] or '', data['variant']
                builtin = name.split('__', 1)[0]
                if builtin == 'Option':
                    condition = ('' if variant in ('None', 'none') else '!') + f'wysna_is_none({value})'
                elif builtin == 'Result':
                    condition = ('wysna_is_ok' if variant == 'Ok' else 'wysna_is_err') + f'({value})'
                else:
                    condition = f'wysna_is_enum_variant({value}, {quote(name)}, {quote(variant)})'
            return [self.write(result, condition, boxed=False)]
        raise AssertionError('Verified MIR contains unsupported operation: ' + kind)
