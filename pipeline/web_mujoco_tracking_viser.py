from __future__ import annotations

import argparse
import logging
import time
from pathlib import Path

import mujoco
import numpy as np
import onnxruntime as ort
import viser
import yaml

log = logging.getLogger(__name__)

_PIPELINE_DIR = Path(__file__).resolve().parent
_DEFAULT_ONNX = _PIPELINE_DIR / "assets" / "proto_tracker" / "unified_pipeline.onnx"


def _mat_to_wxyz(mat9: np.ndarray) -> tuple[float, float, float, float]:
    quat = np.zeros(4, dtype=np.float64)
    mujoco.mju_mat2Quat(quat, mat9)
    return tuple(float(x) for x in quat)


class MujocoViserMeshViewer:
    """
    Mirror current MuJoCo visual geom poses into Viser.

    Physics/tracking is NOT done here.
    This only displays model/data current state in the browser.
    Mesh geometry is read from MuJoCo compiled mesh arrays, not raw STL.
    """

    def __init__(
        self,
        server: viser.ViserServer,
        model: mujoco.MjModel,
        data: mujoco.MjData,
        scene_prefix: str = "g1_tracking",
        max_meshes: int | None = None,
    ):
        self.server = server
        self.model = model
        self.data = data
        self.scene_prefix = scene_prefix.strip("/")
        self.handles: list[tuple[int, object]] = []
        self._create_scene(max_meshes=max_meshes)

    def _geom_name(self, geom_id: int) -> str:
        name = mujoco.mj_id2name(self.model, mujoco.mjtObj.mjOBJ_GEOM, geom_id)
        return name if name else f"geom_{geom_id}"

    def _is_visual_mesh(self, geom_id: int) -> bool:
        name = self._geom_name(geom_id)
        group = int(self.model.geom_group[geom_id])
        gtype = int(self.model.geom_type[geom_id])

        if name == "floor":
            return False
        if group == 3:
            return False
        return gtype == int(mujoco.mjtGeom.mjGEOM_MESH)

    def _create_scene(self, max_meshes: int | None):
        self.server.gui.add_markdown(
            "**MuJoCo G1 Tracking Viewer**  \n"
            "Live ONNX tracker + MuJoCo physics, displayed through Viser."
        )

        self.server.scene.add_grid(
            f"{self.scene_prefix}/grid",
            width=4.0,
            height=4.0,
            position=(0.0, 0.0, 0.0),
        )

        created = 0

        for geom_id in range(self.model.ngeom):
            if max_meshes is not None and created >= max_meshes:
                break

            if not self._is_visual_mesh(geom_id):
                continue

            name = self._geom_name(geom_id)
            mesh_id = int(self.model.geom_dataid[geom_id])
            if mesh_id < 0:
                continue

            vadr = int(self.model.mesh_vertadr[mesh_id])
            vnum = int(self.model.mesh_vertnum[mesh_id])
            fadr = int(self.model.mesh_faceadr[mesh_id])
            fnum = int(self.model.mesh_facenum[mesh_id])

            vertices = np.asarray(
                self.model.mesh_vert[vadr : vadr + vnum],
                dtype=np.float32,
            )
            faces = np.asarray(
                self.model.mesh_face[fadr : fadr + fnum],
                dtype=np.uint32,
            )

            pos = tuple(float(x) for x in self.data.geom_xpos[geom_id])
            wxyz = _mat_to_wxyz(self.data.geom_xmat[geom_id])

            handle = self.server.scene.add_mesh_simple(
                name=f"{self.scene_prefix}/mesh/{created:03d}_{name}",
                vertices=vertices,
                faces=faces,
                color=(185, 185, 185),
                position=pos,
                wxyz=wxyz,
            )

            self.handles.append((geom_id, handle))

            log.info(
                "created mesh %02d geom_id=%d name=%s verts=%s faces=%s",
                created,
                geom_id,
                name,
                vertices.shape,
                faces.shape,
            )

            created += 1

            # Slow initial upload slightly for remote WebSocket ingress.
            if created % 3 == 0:
                time.sleep(0.05)

        log.info(
            "[MujocoViserMeshViewer] created=%d visual mesh handles, ngeom=%d, nmesh=%d",
            created,
            self.model.ngeom,
            self.model.nmesh,
        )

    def update(self):
        for geom_id, handle in self.handles:
            handle.position = tuple(float(x) for x in self.data.geom_xpos[geom_id])
            handle.wxyz = _mat_to_wxyz(self.data.geom_xmat[geom_id])


def run_tracking_viser(
    motion_data: dict,
    onnx_path: str | None,
    host: str,
    port: int,
    loops: int,
    vis_fps: float,
    realtime: bool,
    max_meshes: int | None,
):
    from pipeline.deploy.motion_utils import MotionPlayer
    from pipeline.deploy.mujoco_runner import (
        build_onnx_inputs,
        load_mujoco_model,
        read_robot_state,
        set_initial_pose,
    )
    from pipeline.deploy.state_utils import (
        apply_heading_offset_np,
        compute_yaw_offset_np,
    )

    onnx_file = str(onnx_path or _DEFAULT_ONNX)
    yaml_path = onnx_file.replace(".onnx", ".yaml")

    if not Path(onnx_file).exists():
        raise FileNotFoundError(f"ONNX model not found: {onnx_file}")
    if not Path(yaml_path).exists():
        raise FileNotFoundError(f"YAML sidecar not found: {yaml_path}")

    with open(yaml_path, "r") as f:
        meta = yaml.safe_load(f)

    robot_meta = meta["robot"]
    timing = meta["timing"]
    motion_meta = meta["motion"]
    control = meta["control"]
    runtime = meta["_runtime"]

    anchor_body_index = robot_meta["anchor_body_index"]
    root_body_index = robot_meta["root_body_index"]
    num_dofs = robot_meta["num_dofs"]
    mjcf_path = robot_meta["mjcf_path"]

    control_dt = float(timing["control_dt"])
    decimation = int(timing["decimation"])
    physics_dt = float(timing["physics_dt"])
    future_step_indices = motion_meta["future_step_indices"]

    stiffness = control["stiffness"]
    damping_vals = control["damping"]
    pd_target_max_accel = control.get("pd_target_max_accel")
    action_ema_alpha = float(control.get("action_ema_alpha", 1.0))
    onnx_name_to_key = runtime["onnx_name_to_in_key"]

    control_hz = 1.0 / control_dt
    vis_fps = max(1.0, float(vis_fps))
    visual_every_n = max(1, int(round(control_hz / vis_fps)))
    actual_vis_fps = control_hz / visual_every_n

    log.info("Control: dt=%.4fs, control_hz=%.1f, decimation=%d", control_dt, control_hz, decimation)
    log.info(
        "Viser update rate: requested=%.1f Hz, actual=%.1f Hz, every %d tracker steps",
        vis_fps,
        actual_vis_fps,
        visual_every_n,
    )

    log.info("Loading ONNX tracker: %s", onnx_file)
    session = ort.InferenceSession(onnx_file, providers=["CPUExecutionProvider"])
    actual_out_names = [out.name for out in session.get_outputs()]

    dummy = {
        inp.name: np.zeros(
            [1 if (d is None or isinstance(d, str)) else d for d in inp.shape],
            dtype=np.float32,
        )
        for inp in session.get_inputs()
    }
    try:
        session.run(actual_out_names, dummy)
    except Exception:
        pass

    log.info("Loading MuJoCo model from tracker YAML mjcf_path: %s", mjcf_path)
    onnx_dir = Path(onnx_file).parent
    model, data = load_mujoco_model(
        mjcf_path,
        stiffness,
        damping_vals,
        physics_dt,
        onnx_dir,
    )

    player = MotionPlayer(motion_data)
    log.info(
        "Motion: %d frames @ %.1f Hz, %.2fs",
        player.total_frames,
        1.0 / player.control_dt,
        player.total_frames * player.control_dt,
    )

    server = viser.ViserServer(host=host, port=port)
    log.info("Viser server started on host=%s port=%d", host, port)

    viewer = MujocoViserMeshViewer(
        server=server,
        model=model,
        data=data,
        scene_prefix="g1_tracking",
        max_meshes=max_meshes,
    )

    status = server.gui.add_markdown("**Status:** initialized")
    pause = server.gui.add_checkbox("Pause", initial_value=False)
    speed_slider = server.gui.add_slider(
        "Playback speed",
        min=0.1,
        max=2.0,
        step=0.1,
        initial_value=1.0,
    )

    log.info("Open platform route mapped to port %d, for example /rerun/", port)

    loop_id = 0
    while loops <= 0 or loop_id < loops:
        loop_id += 1

        set_initial_pose(model, data, player)
        mujoco.mj_forward(model, data)
        viewer.update()

        prev_pd = None
        prev_prev_pd = None
        ema_prev_targets = None
        prev_actions = None
        heading_offset = None

        loop_start = time.perf_counter()

        for frame_idx in range(player.total_frames):
            while pause.value:
                viewer.update()
                time.sleep(0.05)

            step_start = time.perf_counter()

            robot_state = read_robot_state(data, anchor_body_index, root_body_index)

            if heading_offset is None:
                robot_anchor = robot_state["body_rot"][anchor_body_index]
                motion_anchor = player.get_state_at_frame(0)["body_rot"][anchor_body_index]
                heading_offset = compute_yaw_offset_np(robot_anchor, motion_anchor)

            future_refs = player.get_future_references(frame_idx, future_step_indices)
            future_refs["body_rot"] = apply_heading_offset_np(
                heading_offset,
                future_refs["body_rot"],
            )

            onnx_inputs = build_onnx_inputs(
                robot_state=robot_state,
                future_refs=future_refs,
                onnx_name_to_key=onnx_name_to_key,
                anchor_body_index=anchor_body_index,
                num_dofs=num_dofs,
                prev_actions=prev_actions,
            )

            ort_out = session.run(actual_out_names, onnx_inputs)
            pd_targets = ort_out[1].squeeze().copy()

            if (
                pd_target_max_accel is not None
                and prev_pd is not None
                and prev_prev_pd is not None
            ):
                delta = pd_targets - prev_pd
                prev_delta = prev_pd - prev_prev_pd
                accel = delta - prev_delta
                clamped_accel = np.clip(
                    accel,
                    -pd_target_max_accel,
                    pd_target_max_accel,
                )
                pd_targets = prev_pd + prev_delta + clamped_accel

            prev_prev_pd = prev_pd
            prev_pd = pd_targets.copy()

            if action_ema_alpha < 1.0:
                if ema_prev_targets is None:
                    ema_prev_targets = pd_targets.copy()

                pd_targets = (
                    action_ema_alpha * pd_targets
                    + (1.0 - action_ema_alpha) * ema_prev_targets
                )
                ema_prev_targets = pd_targets.copy()

            prev_actions = pd_targets.copy()

            # Real tracking simulation:
            # ONNX tracker output -> PD targets -> MuJoCo controls -> mj_step.
            data.ctrl[:] = pd_targets
            for _ in range(decimation):
                mujoco.mj_step(model, data)

            if frame_idx % visual_every_n == 0:
                viewer.update()

            if frame_idx % 50 == 0:
                root_h = float(data.qpos[2])
                status.content = (
                    f"**Status:** loop={loop_id}, "
                    f"step={frame_idx}/{player.total_frames}, "
                    f"root_h={root_h:.3f}"
                )
                log.info(
                    "loop=%d step=%4d/%d root_h=%.3f",
                    loop_id,
                    frame_idx,
                    player.total_frames,
                    root_h,
                )

            if realtime:
                speed = max(float(speed_slider.value), 0.1)
                target_dt = control_dt / speed
                elapsed = time.perf_counter() - step_start
                sleep_s = target_dt - elapsed
                if sleep_s > 0:
                    time.sleep(sleep_s)

        wall = time.perf_counter() - loop_start
        sim_s = player.total_frames * control_dt
        log.info("Loop %d done: sim=%.2fs wall=%.2fs", loop_id, sim_s, wall)

    status.content = "**Status:** finished"
    log.info("Finished requested loops. Keeping process alive for viewer.")
    while True:
        time.sleep(1.0)


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")

    parser = argparse.ArgumentParser(
        description="Kimodo/ZSMT MuJoCo G1 tracking Web viewer using Viser"
    )

    input_group = parser.add_mutually_exclusive_group(required=True)
    input_group.add_argument("--csv", type=str, help="Kimodo G1 qpos CSV")
    input_group.add_argument("--npz", type=str, help="Kimodo or pipeline NPZ")
    input_group.add_argument("--prompt", type=str, help="Text prompt; calls Kimodo generation first")

    parser.add_argument("--duration", type=float, default=4.0)
    parser.add_argument("--onnx", type=str, default=None)
    parser.add_argument("--host", type=str, default="0.0.0.0")
    parser.add_argument("--port", "--viser-port", dest="port", type=int, default=9878)
    parser.add_argument("--loops", type=int, default=0, help="<=0 means infinite")
    parser.add_argument("--vis-fps", type=float, default=10.0)
    parser.add_argument("--no-realtime", action="store_true")
    parser.add_argument(
        "--max-meshes",
        type=int,
        default=None,
        help="Debug only: limit number of visual meshes. Omit for full robot.",
    )

    args = parser.parse_args()

    if args.prompt:
        log.info("=== Step 1: Generating motion with Kimodo ===")
        from pipeline.run_g1_zeroshot import generate_motion
        qpos, fps = generate_motion(args.prompt, args.duration)
    elif args.csv:
        log.info("=== Step 1: Loading motion from CSV ===")
        from pipeline.run_g1_zeroshot import load_motion
        qpos, fps = load_motion(args.csv)
    else:
        log.info("=== Step 1: Loading motion from NPZ ===")
        from pipeline.run_g1_zeroshot import load_motion
        qpos, fps = load_motion(args.npz)

    log.info("=== Step 2: Converting motion to ProtoMotions format ===")
    from pipeline.run_g1_zeroshot import convert_motion
    motion_data = convert_motion(qpos, fps, proto_mjcf_path=None)

    log.info("=== Step 3: Running ONNX tracker + MuJoCo + Viser Web ===")
    run_tracking_viser(
        motion_data=motion_data,
        onnx_path=args.onnx,
        host=args.host,
        port=args.port,
        loops=args.loops,
        vis_fps=args.vis_fps,
        realtime=not args.no_realtime,
        max_meshes=args.max_meshes,
    )


if __name__ == "__main__":
    main()
