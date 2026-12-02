/* Internal runtime domain. Include wysna_runtime.h rather than this file. */
#ifndef WYSNA_RUNTIME_STDLIB_H
#define WYSNA_RUNTIME_STDLIB_H
#ifndef WYSNA_RUNTIME_H
#error "Include wysna_runtime.h before internal runtime headers"
#endif

/* Native C99 accelerators preserving exact std/encoding, std/csv, and std/parse contracts. */
static inline WListBuf* wysna_stdlib_new_list_buf(int32_t init_cap, bool scalar_only) {
    uint8_t flags = 0;
    WListBuf* b = wysna_alloc_list_buf(&flags);
    b->refcount = 1;
    b->len = 0;
    b->scalar_only = scalar_only ? 1 : 0;
    b->flags = flags;
    if (init_cap <= WYSNA_LIST_INLINE_CAP) {
        b->cap = WYSNA_LIST_INLINE_CAP;
        b->data = b->inline_data;
    } else {
        b->cap = init_cap;
        b->data = (WVal*)wysna_alloc_safe(sizeof(WVal) * (size_t)init_cap);
    }
    wysna_mem_on_alloc();
    return b;
}

static inline void wysna_stdlib_raw_list_push(WListBuf* b, WVal owned_elem) {
    if (W_UNLIKELY(b->len >= b->cap)) {
        if (b->cap > INT32_MAX / 2) wysna_runtime_fail("W4003", "List too large");
        int32_t new_cap = b->cap > 0 ? b->cap * 2 : 8;
        if (wysna_list_uses_inline(b)) {
            WVal* heap_data = (WVal*)wysna_alloc_safe(sizeof(WVal) * (size_t)new_cap);
            if (b->len > 0) memcpy(heap_data, b->inline_data, sizeof(WVal) * (size_t)b->len);
            b->data = heap_data;
        } else {
            b->data = (WVal*)wysna_realloc_safe(b->data, sizeof(WVal) * (size_t)new_cap);
        }
        b->cap = new_cap;
    }
    b->data[b->len++] = owned_elem;
}

static inline uint8_t wysna_stdlib_normalize_byte(int64_t value) {
    int64_t rem = value % 256;
    if (rem < 0) rem += 256;
    return (uint8_t)rem;
}

WYSNA_RT_FN WVal wysna_stdlib_base64_encode(WVal data, WVal alphabet, bool pad) {
    WListBuf* b = wysna_as_list(data);
    if (W_UNLIKELY(!b)) wysna_runtime_fail("W4003", "Expected list[int] in base64 encoder");
    if (b->len == 0) return wysna_sso_from_n("", 0);
    char alpha_buf[7];
    size_t alpha_len = 0;
    const char* alpha = wysna_str_bytes(alphabet, alpha_buf, &alpha_len);
    if (W_UNLIKELY(alpha_len < 64)) wysna_runtime_fail("W4003", "Invalid base64 alphabet length");

    size_t n = (size_t)b->len;
    size_t full = n / 3;
    size_t rem = n % 3;
    size_t out_len = full * 4 + (rem ? (pad ? 4 : (rem + 1)) : 0);
    char* out = (char*)wysna_alloc_safe(out_len + 1);
    size_t pos = 0;

    if (wysna_list_is_u8(b)) {
        const uint8_t* bytes = (const uint8_t*)b->data;
        size_t full_bytes = full * 3;
        for (size_t i = 0; i < full_bytes; i += 3) {
            uint32_t triple = ((uint32_t)bytes[i] << 16) | ((uint32_t)bytes[i + 1] << 8) | (uint32_t)bytes[i + 2];
            out[pos++] = alpha[(triple >> 18) & 0x3Fu];
            out[pos++] = alpha[(triple >> 12) & 0x3Fu];
            out[pos++] = alpha[(triple >> 6) & 0x3Fu];
            out[pos++] = alpha[triple & 0x3Fu];
        }
        if (rem == 1) {
            uint32_t triple = (uint32_t)bytes[full_bytes] << 16;
            out[pos++] = alpha[(triple >> 18) & 0x3Fu];
            out[pos++] = alpha[(triple >> 12) & 0x3Fu];
            if (pad) { out[pos++] = '='; out[pos++] = '='; }
        } else if (rem == 2) {
            uint32_t triple = ((uint32_t)bytes[full_bytes] << 16) | ((uint32_t)bytes[full_bytes + 1] << 8);
            out[pos++] = alpha[(triple >> 18) & 0x3Fu];
            out[pos++] = alpha[(triple >> 12) & 0x3Fu];
            out[pos++] = alpha[(triple >> 6) & 0x3Fu];
            if (pad) { out[pos++] = '='; }
        }
    } else {
        const WVal* vals = b->data;
        size_t full_bytes = full * 3;
        for (size_t i = 0; i < full_bytes; i += 3) {
            uint32_t b0 = wysna_stdlib_normalize_byte(wysna_as_int(vals[i]));
            uint32_t b1 = wysna_stdlib_normalize_byte(wysna_as_int(vals[i + 1]));
            uint32_t b2 = wysna_stdlib_normalize_byte(wysna_as_int(vals[i + 2]));
            uint32_t triple = (b0 << 16) | (b1 << 8) | b2;
            out[pos++] = alpha[(triple >> 18) & 0x3Fu];
            out[pos++] = alpha[(triple >> 12) & 0x3Fu];
            out[pos++] = alpha[(triple >> 6) & 0x3Fu];
            out[pos++] = alpha[triple & 0x3Fu];
        }
        if (rem == 1) {
            uint32_t b0 = wysna_stdlib_normalize_byte(wysna_as_int(vals[full_bytes]));
            uint32_t triple = b0 << 16;
            out[pos++] = alpha[(triple >> 18) & 0x3Fu];
            out[pos++] = alpha[(triple >> 12) & 0x3Fu];
            if (pad) { out[pos++] = '='; out[pos++] = '='; }
        } else if (rem == 2) {
            uint32_t b0 = wysna_stdlib_normalize_byte(wysna_as_int(vals[full_bytes]));
            uint32_t b1 = wysna_stdlib_normalize_byte(wysna_as_int(vals[full_bytes + 1]));
            uint32_t triple = (b0 << 16) | (b1 << 8);
            out[pos++] = alpha[(triple >> 18) & 0x3Fu];
            out[pos++] = alpha[(triple >> 12) & 0x3Fu];
            out[pos++] = alpha[(triple >> 6) & 0x3Fu];
            if (pad) { out[pos++] = '='; }
        }
    }
    out[out_len] = '\0';
    if (out_len <= 6) {
        WVal sso = wysna_sso_from_n(out, out_len);
        free(out);
        return sso;
    }
    return wysna_owned_str_n(out, out_len);
}

static inline int wysna_stdlib_b64_decode_char(unsigned char code, bool url_safe) {
    if (code >= 'A' && code <= 'Z') return (int)(code - 'A');
    if (code >= 'a' && code <= 'z') return (int)(code - 'a' + 26);
    if (code >= '0' && code <= '9') return (int)(code - '0' + 52);
    if (url_safe) {
        if (code == '-') return 62;
        if (code == '_') return 63;
    } else {
        if (code == '+') return 62;
        if (code == '/') return 63;
    }
    return -1;
}

static inline WVal wysna_stdlib_encoding_error(
    const char* err_struct_name, WVal codec_name, const char* message, int64_t position
) {
    static const char* const keys[3] = { "codec", "message", "position" };
    WVal pos_val = wysna_int(position);
    WVal vals[3] = { codec_name, wysna_str(message), pos_val };
    WVal st = wysna_make_struct_static(err_struct_name, 3, keys, vals);
    wysna_release(pos_val);
    return wysna_err(st);
}

WYSNA_RT_FN WVal wysna_stdlib_base64_decode(
    WVal encoded, WVal codec_name, bool url_safe, bool require_padding, const char* err_struct_name
) {
    char eb[7];
    size_t n = 0;
    const char* s = wysna_str_bytes(encoded, eb, &n);
    if (n == 0) {
        return wysna_ok(wysna_make_list(0, NULL));
    }
    if (require_padding && (n % 4) != 0) {
        return wysna_stdlib_encoding_error(
            err_struct_name, codec_name, "base64 input length must be a multiple of 4", (int64_t)n
        );
    }
    if (!require_padding && (n % 4) == 1) {
        return wysna_stdlib_encoding_error(
            err_struct_name, codec_name, "invalid base64url length", (int64_t)n
        );
    }
    size_t unpadded_len = n;
    int64_t pad_count = 0;
    while (unpadded_len > 0 && (unsigned char)s[unpadded_len - 1] == 61) {
        unpadded_len--;
        pad_count++;
    }
    if (pad_count > 2) {
        return wysna_stdlib_encoding_error(
            err_struct_name, codec_name, "invalid base64 padding", (int64_t)unpadded_len
        );
    }
    if (pad_count > 0 && (n % 4) != 0) {
        return wysna_stdlib_encoding_error(
            err_struct_name, codec_name, "padded base64url length must be a multiple of 4", (int64_t)n
        );
    }

    size_t rem_tail = unpadded_len % 4;
    size_t est_bytes = (unpadded_len / 4) * 3 + (rem_tail == 2 ? 1 : (rem_tail == 3 ? 2 : 0));
    WListBuf* out = wysna_stdlib_new_list_buf((int32_t)est_bytes, true);
    WVal out_val = wysna_make_hi_ptr(WVAL_HI_LIST, out);
    WVal* dst = out->data;
    size_t out_idx = 0;
    size_t i = 0;

    while (i < unpadded_len) {
        size_t rem = unpadded_len - i;
        if (W_UNLIKELY(rem == 1)) {
            wysna_release(out_val);
            return wysna_stdlib_encoding_error(
                err_struct_name, codec_name, "truncated base64 quantum", (int64_t)i
            );
        }
        int v0 = wysna_stdlib_b64_decode_char((unsigned char)s[i], url_safe);
        if (W_UNLIKELY(v0 < 0)) {
            wysna_release(out_val);
            return wysna_stdlib_encoding_error(
                err_struct_name, codec_name, "invalid base64 character", (int64_t)i
            );
        }
        int v1 = wysna_stdlib_b64_decode_char((unsigned char)s[i + 1], url_safe);
        if (W_UNLIKELY(v1 < 0)) {
            wysna_release(out_val);
            return wysna_stdlib_encoding_error(
                err_struct_name, codec_name, "invalid base64 character", (int64_t)(i + 1)
            );
        }
        if (rem == 2) {
            uint32_t val = ((uint32_t)v0 << 6) | (uint32_t)v1;
            dst[out_idx++] = wysna_int_inline((int64_t)((val >> 4) & 0xFFu));
            break;
        }
        int v2 = wysna_stdlib_b64_decode_char((unsigned char)s[i + 2], url_safe);
        if (W_UNLIKELY(v2 < 0)) {
            wysna_release(out_val);
            return wysna_stdlib_encoding_error(
                err_struct_name, codec_name, "invalid base64 character", (int64_t)(i + 2)
            );
        }
        if (rem == 3) {
            uint32_t val = ((uint32_t)v0 << 12) | ((uint32_t)v1 << 6) | (uint32_t)v2;
            dst[out_idx++] = wysna_int_inline((int64_t)((val >> 10) & 0xFFu));
            dst[out_idx++] = wysna_int_inline((int64_t)((val >> 2) & 0xFFu));
            break;
        }
        int v3 = wysna_stdlib_b64_decode_char((unsigned char)s[i + 3], url_safe);
        if (W_UNLIKELY(v3 < 0)) {
            wysna_release(out_val);
            return wysna_stdlib_encoding_error(
                err_struct_name, codec_name, "invalid base64 character", (int64_t)(i + 3)
            );
        }
        uint32_t val = ((uint32_t)v0 << 18) | ((uint32_t)v1 << 12) | ((uint32_t)v2 << 6) | (uint32_t)v3;
        dst[out_idx++] = wysna_int_inline((int64_t)((val >> 16) & 0xFFu));
        dst[out_idx++] = wysna_int_inline((int64_t)((val >> 8) & 0xFFu));
        dst[out_idx++] = wysna_int_inline((int64_t)(val & 0xFFu));
        i += 4;
    }
    out->len = (int32_t)out_idx;
    return wysna_ok(out_val);
}

static inline WVal wysna_stdlib_csv_error(
    const char* err_struct_name, int64_t line, int64_t column, const char* message
) {
    static const char* const keys[3] = { "line", "column", "message" };
    WVal line_val = wysna_int(line);
    WVal col_val = wysna_int(column);
    WVal vals[3] = { line_val, col_val, wysna_str(message) };
    WVal st = wysna_make_struct_static(err_struct_name, 3, keys, vals);
    wysna_release(line_val);
    wysna_release(col_val);
    return wysna_err(st);
}

WYSNA_RT_FN WVal wysna_stdlib_csv_parse(WVal source, const char* err_struct_name) {
    char sb[7];
    size_t total = 0;
    const char* s = wysna_str_bytes(source, sb, &total);
    if (total == 0) {
        return wysna_ok(wysna_make_list(0, NULL));
    }

    WListBuf* rows = wysna_stdlib_new_list_buf(64, false);
    WVal rows_val = wysna_make_hi_ptr(WVAL_HI_LIST, rows);
    int32_t expected_cols = 8;

    size_t qcap = 128;
    char* qbuf = NULL;

    size_t index = 0;
    int64_t line = 1;
    int64_t col = 1;

    while (index < total) {
        WListBuf* row = wysna_stdlib_new_list_buf(expected_cols, false);
        WVal row_val = wysna_make_hi_ptr(WVAL_HI_LIST, row);
        bool expect_field = true;
        while (expect_field) {
            expect_field = false;
            if (index < total && (unsigned char)s[index] == 34) {
                int64_t start_line = line;
                int64_t start_col = col;
                index++;
                col++;
                size_t first_chunk_start = index;
                size_t first_chunk_end = index;
                size_t qlen = 0;
                bool multi_chunk = false;
                bool closed = false;
                while (index < total) {
                    unsigned char b = (unsigned char)s[index];
                    if (b == 34) {
                        if (index + 1 < total && (unsigned char)s[index + 1] == 34) {
                            size_t chunk_len = index - first_chunk_start;
                            if (!multi_chunk) {
                                size_t need = chunk_len + 2;
                                if (!qbuf) {
                                    while (qcap < need) qcap *= 2;
                                    qbuf = (char*)wysna_alloc_safe(qcap);
                                } else if (qcap < need) {
                                    while (qcap < need) qcap *= 2;
                                    qbuf = (char*)wysna_realloc_safe(qbuf, qcap);
                                }
                                if (chunk_len > 0) memcpy(qbuf, s + first_chunk_start, chunk_len);
                                qlen = chunk_len;
                                multi_chunk = true;
                            }
                            if (qlen + 2 > qcap) {
                                while (qcap < qlen + 2) qcap *= 2;
                                qbuf = (char*)wysna_realloc_safe(qbuf, qcap);
                            }
                            qbuf[qlen++] = '"';
                            index += 2;
                            col += 2;
                            first_chunk_start = index;
                        } else {
                            first_chunk_end = index;
                            index++;
                            col++;
                            closed = true;
                            break;
                        }
                    } else {
                        size_t chunk_start = index;
                        while (index < total) {
                            unsigned char cb = (unsigned char)s[index];
                            if (cb == 34) break;
                            if (cb == 10) {
                                line++;
                                col = 1;
                            } else if (cb < 128 || cb >= 192) {
                                col++;
                            }
                            index++;
                        }
                        if (multi_chunk) {
                            size_t chunk_len = index - chunk_start;
                            if (qlen + chunk_len + 1 > qcap) {
                                while (qcap < qlen + chunk_len + 1) qcap *= 2;
                                qbuf = (char*)wysna_realloc_safe(qbuf, qcap);
                            }
                            if (chunk_len > 0) memcpy(qbuf + qlen, s + chunk_start, chunk_len);
                            qlen += chunk_len;
                            first_chunk_start = index;
                        }
                    }
                }
                if (W_UNLIKELY(!closed)) {
                    free(qbuf);
                    wysna_release(row_val);
                    wysna_release(rows_val);
                    return wysna_stdlib_csv_error(
                        err_struct_name, start_line, start_col, "unterminated quoted CSV field"
                    );
                }
                WVal field_str = multi_chunk
                    ? wysna_copy_str_n(qbuf, qlen)
                    : wysna_copy_str_n(s + first_chunk_start, first_chunk_end - first_chunk_start);
                wysna_stdlib_raw_list_push(row, field_str);
                if (index < total) {
                    unsigned char after = (unsigned char)s[index];
                    if (W_UNLIKELY(after != 44 && after != 10 && after != 13)) {
                        free(qbuf);
                        wysna_release(row_val);
                        wysna_release(rows_val);
                        return wysna_stdlib_csv_error(
                            err_struct_name, line, col, "unexpected character after closing quote in CSV field"
                        );
                    }
                }
            } else {
                size_t field_start = index;
                while (index < total) {
                    unsigned char b = (unsigned char)s[index];
                    if (W_UNLIKELY(b == 34)) {
                        free(qbuf);
                        wysna_release(row_val);
                        wysna_release(rows_val);
                        return wysna_stdlib_csv_error(
                            err_struct_name, line, col, "unexpected quote inside unquoted CSV field"
                        );
                    }
                    if (b == 44 || b == 10 || b == 13) break;
                    index++;
                    if (b < 128 || b >= 192) col++;
                }
                wysna_stdlib_raw_list_push(row, wysna_copy_str_n(s + field_start, index - field_start));
            }

            if (index < total && (unsigned char)s[index] == 44) {
                index++;
                col++;
                expect_field = true;
            } else if (index < total && (unsigned char)s[index] == 13) {
                index++;
                if (index < total && (unsigned char)s[index] == 10) {
                    index++;
                }
                line++;
                col = 1;
            } else if (index < total && (unsigned char)s[index] == 10) {
                index++;
                line++;
                col = 1;
            }
        }
        expected_cols = row->len > WYSNA_LIST_INLINE_CAP ? row->len : WYSNA_LIST_INLINE_CAP;
        wysna_stdlib_raw_list_push(rows, row_val);
    }
    free(qbuf);
    return wysna_ok(rows_val);
}

static inline WVal wysna_stdlib_parse_error(
    const char* err_struct_name, int64_t offset, const char* message
) {
    static const char* const keys[2] = { "offset", "message" };
    WVal off_val = wysna_int(offset);
    WVal vals[2] = { off_val, wysna_str(message) };
    WVal st = wysna_make_struct_static(err_struct_name, 2, keys, vals);
    wysna_release(off_val);
    return wysna_err(st);
}

WYSNA_RT_FN WVal wysna_stdlib_parse_int(WVal text, const char* err_struct_name) {
    char sb[7];
    size_t n = 0;
    const char* s = wysna_str_bytes(text, sb, &n);
    size_t start = 0;
    while (start < n && wysna_is_ascii_ws((unsigned char)s[start])) start++;
    size_t end = n;
    while (end > 0 && wysna_is_ascii_ws((unsigned char)s[end - 1])) end--;

    size_t index = start;
    bool negative = false;
    if (index < end) {
        unsigned char sign = (unsigned char)s[index];
        if (sign == 45 || sign == 43) {
            negative = (sign == 45);
            index++;
        }
    }
    if (index == end) {
        return wysna_stdlib_parse_error(err_struct_name, (int64_t)index, "expected integer");
    }
    int64_t limit = negative ? INT64_MIN : -INT64_MAX;
    int64_t value = 0;
    while (index < end) {
        unsigned char b = (unsigned char)s[index];
        if (W_UNLIKELY(b < 48 || b > 57)) {
            return wysna_stdlib_parse_error(err_struct_name, (int64_t)index, "expected ASCII digit");
        }
        int64_t next = (int64_t)(b - 48);
        if (W_UNLIKELY(value < limit / 10)) {
            return wysna_stdlib_parse_error(err_struct_name, (int64_t)index, "integer overflow");
        }
        value *= 10;
        if (W_UNLIKELY(value < limit + next)) {
            return wysna_stdlib_parse_error(err_struct_name, (int64_t)index, "integer overflow");
        }
        value -= next;
        index++;
    }
    return wysna_ok(wysna_int(negative ? value : -value));
}

#endif /* WYSNA_RUNTIME_STDLIB_H */
