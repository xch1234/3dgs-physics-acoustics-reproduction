"""Verify the delivered release and its half-time-step reference."""
import argparse, hashlib, json, shutil
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent

def read(path):
    with np.load(path, allow_pickle=False) as f:
        return {k: f[k] for k in f.files}

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--input",type=Path,default=HERE/"outputs/light_pluck_compensated")
    parser.add_argument("--reference",type=Path,default=HERE/"outputs/light_pluck_compensated_dt05us")
    args=parser.parse_args()
    out, ref=args.input.resolve(), args.reference.resolve()
    a,b=read(out/"release.npz"),read(ref/"release.npz")
    ca=json.loads((out/"simulation_checks.json").read_text())
    cb=json.loads((ref/"simulation_checks.json").read_text())
    sa=json.loads((out/"scene.json").read_text())
    sb=json.loads((ref/"scene.json").read_text())
    n=len(a["point_id"])
    for k in ("point_id","x_rest","fixed_mask","driven_mask","mass_kg"):
        assert np.array_equal(a[k],b[k]), k
    assert len(np.unique(a["point_id"]))==n
    assert np.isclose(sa["dt_s"],2*sb["dt_s"],rtol=1e-12,atol=0)
    assert sa["material"]==sb["material"]
    assert sa["release_step"]==140000 and sb["release_step"]==280000
    assert ca["release_exported"] and cb["release_exported"]
    assert np.isclose(float(a["release_time_s"]),.14)
    fixed=a["fixed_mask"].astype(bool)
    driven=a["driven_mask"].astype(bool)
    u=a["x_release"]-a["x_rest"]
    du=a["x_release"]-b["x_release"]
    dv=a["v_release"]-b["v_release"]
    mass=a["mass_kg"].astype(float)
    for run in (a,b):
        for key in ("x_rest","x_release","v_release","mass_kg","F_release"):
            assert np.isfinite(run[key]).all(), key
        assert np.array_equal(run["x_release"][fixed],run["x_rest"][fixed])
        assert np.all(run["v_release"][fixed]==0)
        assert np.linalg.det(run["F_release"]).min()>.5
    assert np.all(mass>0) and np.isclose(mass.sum(),.12*.04*.04*1070,rtol=1e-6)
    relative=float(np.sqrt(np.sum(mass[:,None]*du**2)/np.sum(mass[:,None]*u**2)))
    maximum_mm=float(np.linalg.norm(du,axis=1).max()*1000)
    velocity_error=float(np.linalg.norm(dv,axis=1).max())
    # Release position is the acoustic handoff; velocity is near a held rest state.
    assert relative < .01 and maximum_mm < .02
    assert velocity_error < .001
    assert np.max(np.abs(u[:,0])) > 1e-5 and np.max(np.abs(u[:,2])) > 1e-6
    assert np.count_nonzero(np.linalg.norm(u,axis=1)==0)==fixed.sum()
    ta,tb=read(out/"trajectory.npz"),read(ref/"trajectory.npz")
    assert np.allclose(ta["time_s"],tb["time_s"],atol=1e-12)
    assert np.isfinite(ta["positions_m"]).all() and np.isfinite(tb["positions_m"]).all()
    assert np.isfinite(ta["velocities_m"]).all() and np.isfinite(tb["velocities_m"]).all()
    post=ta["time_s"]>=float(a["release_time_s"])
    trace_delta=ta["positions_m"][post]-tb["positions_m"][post]
    tipa=ta["positions_m"][post][:,driven,1].mean(axis=1)
    tipb=tb["positions_m"][post][:,driven,1].mean(axis=1)
    report=dict(passed_release_checks=True,point_count=n,full_3d_particles=True,
        particle_ids_unique=True,all_arrays_finite=True,fixed_particle_count=int(fixed.sum()),
        driven_particle_count=int(driven.sum()),actual_release_time_s=float(a["release_time_s"]),
        dt_s=sa["dt_s"],reference_dt_s=sb["dt_s"],
        executed_steps=ca["executed_steps"],reference_executed_steps=cb["executed_steps"],
        total_mass_kg=float(mass.sum()),
        root_max_displacement_mm=float(np.linalg.norm(u[fixed],axis=1).max()*1000),
        driven_mean_y_displacement_mm=float(u[driven,1].mean()*1000),
        release_max_speed_m_s=float(np.linalg.norm(a["v_release"],axis=1).max()),
        release_displacement_min_mm=(u.min(axis=0)*1000).tolist(),
        release_displacement_max_mm=(u.max(axis=0)*1000).tolist(),
        release_mass_weighted_relative_displacement_difference=relative,
        release_max_displacement_difference_mm=maximum_mm,
        release_max_velocity_difference_m_s=velocity_error,
        release_max_F_difference=float(np.abs(a["F_release"]-b["F_release"]).max()),
        all_sampled_root_drift_mm=max(r["root_max_displacement_mm"] for r in ca["audits"]),
        all_sampled_min_det_F=min(r["min_det_F"] for r in ca["audits"]),
        all_sampled_max_det_F=max(r["max_det_F"] for r in ca["audits"]),
        postrelease_max_particle_difference_mm=float(np.linalg.norm(trace_delta,axis=2).max()*1000),
        postrelease_max_mean_tip_difference_mm=float(np.max(np.abs(tipa-tipb))*1000),
        interpretation="Release-state time-step agreement only. Free-motion amplitude/phase and MPM/FEM frequency equivalence are not validated by this check.",
        precision_fix="Local pure-elastic G2P fork: Kahan sums for positions and F + dt*(grad_v*F). Original upstream files unchanged.",
        rejected_outputs=["light_pluck","light_pluck_dt05us"],
        source_hashes={str(v):digest(v) for v in (out/"release.npz",ref/"release.npz")})
    validation=out/"validation"
    validation.mkdir(exist_ok=True)
    for name in ("release.npz","scene.json","config.json","simulation_checks.json"):
        shutil.copy2(ref/name,validation/("dt05us_"+name))
    (out/"numerical_validation.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2))

if __name__=="__main__":
    main()
