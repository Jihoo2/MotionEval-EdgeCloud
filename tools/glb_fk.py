"""GLB 애니메이션을 Forward Kinematics로 계산해 프레임별 Bone 월드 좌표(m, Y-up)를 구한다.

교과 10 팀 코드(G5_skeleton/subject10_team_pilot/src/glb_utils.py)를 함수 단위로 정리한 것.
"""
import json
import struct

import numpy as np

COMPONENT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def read_glb(path):
    """GLB 파일을 JSON 헤더와 바이너리 버퍼로 나눈다."""
    data = open(path, "rb").read()
    json_len, _ = struct.unpack("<II", data[12:20])
    gltf = json.loads(data[20:20 + json_len])
    off = 20 + json_len
    bin_len, _ = struct.unpack("<II", data[off:off + 8])
    return gltf, data[off + 8:off + 8 + bin_len]


def read_accessor(gltf, buf, index):
    """accessor 하나를 (count, width) 배열로 읽는다."""
    a = gltf["accessors"][index]
    view = gltf["bufferViews"][a["bufferView"]]
    offset = view.get("byteOffset", 0) + a.get("byteOffset", 0)
    dtype, width = COMPONENT[a["componentType"]], WIDTH[a["type"]]
    item = np.dtype(dtype).itemsize * width
    stride = view.get("byteStride")
    if stride and stride != item:
        raw = np.frombuffer(buf, np.uint8, a["count"] * stride, offset).reshape(a["count"], stride)
        arr = raw[:, :item].copy().view(dtype)
    else:
        arr = np.frombuffer(buf, dtype, a["count"] * width, offset)
    return arr.reshape(a["count"], width).astype(np.float64)


def quat_to_matrix(q):
    """쿼터니언(x, y, z, w)을 3x3 회전행렬로 바꾼다."""
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def slerp(a, b, t):
    """두 쿼터니언 사이를 구면 보간한다."""
    d = np.dot(a, b)
    if d < 0:
        b, d = -b, -d
    if d > 0.9995:
        r = a + t * (b - a)
        return r / np.linalg.norm(r)
    th = np.arccos(d)
    return (np.sin((1 - t) * th) * a + np.sin(t * th) * b) / np.sin(th)


def sample_channel(times, values, t, path, interp):
    """키프레임 채널에서 시각 t의 값을 구한다."""
    if t <= times[0]:
        return values[0]
    if t >= times[-1]:
        return values[-1]
    i = np.searchsorted(times, t) - 1
    u = (t - times[i]) / (times[i + 1] - times[i])
    if interp == "STEP":
        return values[i]
    if path == "rotation":
        return slerp(values[i], values[i + 1], u)
    return values[i] * (1 - u) + values[i + 1] * u


def read_channels(gltf, buf):
    """첫 번째 애니메이션의 채널 목록과 전체 길이(초)를 읽는다."""
    anim = gltf["animations"][0]
    channels, duration = [], 0.0
    for c in anim["channels"]:
        s = anim["samplers"][c["sampler"]]
        times = read_accessor(gltf, buf, s["input"])[:, 0]
        values = read_accessor(gltf, buf, s["output"])
        duration = max(duration, times[-1])
        channels.append((c["target"]["node"], c["target"]["path"], times, values, s.get("interpolation", "LINEAR")))
    return channels, duration


def node_order(nodes):
    """부모가 자식보다 먼저 오도록 노드 순서를 만든다."""
    parent = {c: i for i, n in enumerate(nodes) for c in n.get("children", [])}
    order, seen = [], set()

    def visit(i):
        if i in seen:
            return
        if i in parent:
            visit(parent[i])
        seen.add(i)
        order.append(i)

    for i in range(len(nodes)):
        visit(i)
    return order, parent


def rest_pose(nodes):
    """노드별 기본 TRS(이동·회전·크기)를 읽는다."""
    return {i: {"translation": np.array(n.get("translation", [0, 0, 0]), float),
                "rotation": np.array(n.get("rotation", [0, 0, 0, 1]), float),
                "scale": np.array(n.get("scale", [1, 1, 1]), float)} for i, n in enumerate(nodes)}


def world_positions(trs, order, parent, joints):
    """한 프레임의 TRS로 관절 월드 좌표를 계산한다."""
    world = {}
    for i in order:
        m = np.eye(4)
        m[:3, :3] = quat_to_matrix(trs[i]["rotation"]) * trs[i]["scale"]
        m[:3, 3] = trs[i]["translation"]
        world[i] = world[parent[i]] @ m if i in parent else m
    return [world[i][:3, 3] for i in joints]


def evaluate(path, fps=30):
    """GLB를 fps 간격으로 평가해 (Bone 이름 목록, (frames, bones, 3) 좌표)를 반환한다."""
    gltf, buf = read_glb(path)
    nodes = gltf["nodes"]
    joints = gltf["skins"][0]["joints"]
    names = [nodes[i]["name"] for i in joints]
    channels, duration = read_channels(gltf, buf)
    order, parent = node_order(nodes)
    base = rest_pose(nodes)
    n_frames = int(np.floor(duration * fps)) + 1
    out = np.zeros((n_frames, len(joints), 3))
    for f in range(n_frames):
        trs = {i: dict(v) for i, v in base.items()}
        for node, path_, times, values, interp in channels:
            trs[node][path_] = sample_channel(times, values, f / fps, path_, interp)
        out[f] = world_positions(trs, order, parent, joints)
    return names, out
