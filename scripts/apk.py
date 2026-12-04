"""Read APK identity and signing certificates using bounded HTTP ranges."""

from hashlib import sha256
from struct import unpack_from
from zipfile import ZipFile


def length_prefixed(data):
    while data:
        length = unpack_from("<I", data)[0]
        if length > len(data) - 4:
            raise ValueError("Truncated APK signing field")
        yield data[4 : 4 + length]
        data = data[4 + length :]


def certificate_hashes(apk, directory_offset):
    apk.seek(directory_offset - 24)
    size, magic = unpack_from("<Q16s", apk.read(24))
    if magic != b"APK Sig Block 42" or not 24 <= size <= 4 * 1024 * 1024:
        raise ValueError("APK signing block v2/v3 missing or unexpected size")
    apk.seek(directory_offset - size - 8)
    block = apk.read(size + 8)
    if unpack_from("<Q", block)[0] != size:
        raise ValueError("Inconsistent APK signing block size")
    position = 8
    signers = set()
    while position < len(block) - 24:
        length, scheme = unpack_from("<QI", block, position)
        end = position + 8 + length
        if length < 4 or end > len(block) - 24:
            raise ValueError("Invalid APK signing pair size")
        if scheme in {0x7109871A, 0xF05368C0, 0x1B93AD61}:
            (sequence,) = length_prefixed(block[position + 12 : end])
            for signer in length_prefixed(sequence):
                signed = next(length_prefixed(signer))
                fields = length_prefixed(signed)
                next(fields)  # Content digests
                cert = next(length_prefixed(next(fields)))
                signers.add(sha256(cert).hexdigest())
        position = end
    if not signers:
        raise ValueError("APK has no v2/v3 signer certificate")
    return sorted(signers)


def utf8_length(data, start):
    first = data[start]
    if first & 0x80:
        return ((first & 0x7F) << 8) | data[start + 1], start + 2
    return first, start + 1


def string_pool(chunk):
    header_size = unpack_from("<H", chunk, 2)[0]
    count, _, flags, start = unpack_from("<IIII", chunk, 8)
    if header_size + count * 4 > len(chunk):
        raise ValueError("Invalid Android string pool offsets")
    strings = []
    for index in range(count):
        position = start + unpack_from("<I", chunk, header_size + index * 4)[0]
        if flags & 0x100:
            _, position = utf8_length(chunk, position)
            size, position = utf8_length(chunk, position)
            strings.append(chunk[position : position + size].decode("utf-8", "surrogatepass"))
        else:
            size = unpack_from("<H", chunk, position)[0]
            position += 2
            if size & 0x8000:
                size = ((size & 0x7FFF) << 16) | unpack_from("<H", chunk, position)[0]
                position += 2
            strings.append(chunk[position : position + size * 2].decode("utf-16-le", "surrogatepass"))
    return strings


def manifest_identity(data):
    kind, position, total = unpack_from("<HHI", data)
    if kind != 3 or total != len(data):
        raise ValueError("Invalid binary AndroidManifest.xml")
    strings = []
    resource_ids = ()
    while position < total:
        kind, header_size, size = unpack_from("<HHI", data, position)
        if not 8 <= header_size <= size <= total - position:
            raise ValueError("Invalid Android XML chunk")
        if kind == 1:
            strings = string_pool(data[position : position + size])
        if kind == 0x180:
            resource_ids = unpack_from(f"<{(size - header_size) // 4}I", data, position + header_size)
        if kind == 0x102:
            start = position + header_size
            _, tag, offset, stride, count = unpack_from("<IIHHH", data, start)
            if strings[tag] != "manifest" or stride < 20:
                raise ValueError("Android manifest root missing")
            attributes = {}
            for index in range(count):
                at = start + offset + index * stride
                if at + 20 > position + size:
                    raise ValueError("Android manifest attribute is truncated")
                namespace, name_index, raw, _, _, value_type, value = unpack_from("<IIIHBBI", data, at)
                resource = resource_ids[name_index] if name_index < len(resource_ids) else 0
                framework_name = {0x0101021B: "versionCode", 0x0101021C: "versionName"}.get(resource)
                name = framework_name or strings[name_index]
                if name not in {"package", "versionName", "versionCode"}:
                    continue
                expected_ns = None if name == "package" else "http://schemas.android.com/apk/res/android"
                if framework_name is None and (None if namespace == 0xFFFFFFFF else strings[namespace]) != expected_ns:
                    continue
                if raw != 0xFFFFFFFF or value_type == 3:
                    attributes[name] = strings[value if raw == 0xFFFFFFFF else raw]
                elif name == "versionCode" and value_type in {0x10, 0x11}:
                    attributes[name] = value
            if not attributes.get("package") or not attributes.get("versionName"):
                raise ValueError("Android package or version missing in APK")
            return attributes
        position += size
    raise ValueError("Android manifest root missing")


def inspect_apk(apk):
    with ZipFile(apk) as archive:
        info = archive.getinfo("AndroidManifest.xml")
        if info.file_size > 4 * 1024 * 1024:
            raise ValueError("Android manifest exceeds inspection limit")
        identity = manifest_identity(archive.read(info))
        identity["certificates"] = certificate_hashes(apk, archive.start_dir)
        return identity
