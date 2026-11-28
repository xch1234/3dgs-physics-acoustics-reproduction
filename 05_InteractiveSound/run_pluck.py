"""Actual native-Windows CUDA MPM pluck, with full 3D particle handoff.

Procedural beam, not a photo-trained 3DGS. Uses original PhysGaussian MPM
kernels with local grid/particle constraints, compensated elastic G2P, and CUDA graphs.
"""
import os
os.environ.setdefault('OMP_NUM_THREADS','1')
os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
import argparse, hashlib, importlib.util, json, shutil, sys, time
from pathlib import Path
from importlib.metadata import version
import numpy as np
import warp as wp

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
SOURCE=ROOT/'01_PhysGaussian/code/PhysGaussian/mpm_solver_warp'
sys.path.insert(0,str(SOURCE))
sys.path.insert(0,str(ROOT/'01_PhysGaussian/code'))
from warp_windows_compat import enable
from mpm_solver_warp import MPM_Simulator_WARP
from mpm_utils import zero_grid,compute_stress_from_F_trial,p2g_apic_with_stress,grid_normalization_and_gravity,g2p
from warp_utils import set_mat33_to_identity

def dump(path,data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--tag',default='light_pluck')
    p.add_argument('--dt',type=float,default=1e-6)
    p.add_argument('--ramp',type=float,default=.04)
    p.add_argument('--hold',type=float,default=.01)
    p.add_argument('--after',type=float,default=.02)
    p.add_argument('--amplitude',type=float,default=.001)
    p.add_argument('--spacing',type=float,default=.0025)
    p.add_argument('--grid',type=int,default=40)
    p.add_argument('--sample-dt',type=float,default=.001)
    p.add_argument('--batch',type=int,default=100)
    p.add_argument('--max-steps',type=int,default=0)
    args=p.parse_args()
    out=HERE/'outputs'/args.tag
    if (out/'simulation_checks.json').exists():
        raise RuntimeError('Completed output exists; use a new --tag to preserve it')
    out.mkdir(parents=True,exist_ok=True)
    dump(out/'config.json',vars(args))
    enable();wp.init()
    assert wp.is_cuda_available()
    device='cuda:0'
    # Stage only local kernel source at an ASCII path for Warp 0.10 codegen.
    source=HERE/'pluck_kernels.py'
    cache=Path(os.environ.get('TEMP',str(Path.home())))/'physgaussian-pluck-kernels'/hashlib.sha256(source.read_bytes()).hexdigest()[:16]
    cache.mkdir(parents=True,exist_ok=True)
    copied=cache/'pluck_kernels.py';shutil.copy2(source,copied)
    spec=importlib.util.spec_from_file_location('local_pluck_kernels',copied)
    kernels=importlib.util.module_from_spec(spec);sys.modules[spec.name]=kernels;spec.loader.exec_module(kernels)
    sizes=np.array([.12,.04,.04]);offset=np.array([.10,.10,.10])
    counts=np.rint(sizes/args.spacing).astype(int)+1
    axes=[np.linspace(-length/2,length/2,int(count)) for length,count in zip(sizes,counts)]
    original=np.stack(np.meshgrid(*axes,indexing='ij'),axis=-1).reshape(-1,3)
    rest=(original+offset).astype(np.float32)
    # Nodal trapezoidal quadrature: full volume, including half endpoint weights.
    weights=[]
    for length,count in zip(sizes,counts):
        a=np.full(int(count),length/(count-1));a[[0,-1]]*=.5;weights.append(a)
    volume=(weights[0][:,None,None]*weights[1][None,:,None]*weights[2][None,None,:]).ravel().astype(np.float32)
    fixed=np.isclose(original[:,0],-.06,atol=1e-9)
    driven=np.isclose(original[:,0],.06,atol=1e-9)
    n=len(rest);release_step=round((args.ramp+args.hold)/args.dt)
    total_steps=round((args.ramp+args.hold+args.after)/args.dt)
    if args.max_steps:total_steps=min(total_steps,args.max_steps)
    sample_stride=round(args.sample_dt/args.dt)
    assert abs(sample_stride*args.dt-args.sample_dt)<1e-12
    assert sample_stride%args.batch==0 and release_step%args.batch==0 and total_steps%args.batch==0
    E=1.4e9;rho=1070.;nu=.35
    wave_speed=np.sqrt(E*(1-nu)/(rho*(1+nu)*(1-2*nu)))
    dx=.2/args.grid
    assert wave_speed*args.dt/dx<.4, 'Conservative elastic CFL exceeded'
    sim=MPM_Simulator_WARP(n,n_grid=args.grid,grid_lim=.2,device=device)
    sim.mpm_state.particle_x=wp.array(rest,dtype=wp.vec3,device=device)
    sim.mpm_state.particle_vol=wp.array(volume,dtype=float,device=device)
    wp.launch(set_mat33_to_identity,dim=n,inputs=[sim.mpm_state.particle_F_trial],device=device)
    sim.set_parameters_dict({'E':E,'nu':nu,'density':rho,'material':'jelly','g':[0.,0.,0.],
                            'rpic_damping':0.,'grid_v_damping_scale':1.},device=device)
    sim.finalize_mu_lam(device=device)
    m=sim.mpm_state.particle_mass.numpy().copy()
    assert np.isclose(m.sum(),np.prod(sizes)*rho,rtol=1e-6)
    tick=wp.zeros(1,dtype=int,device=device)
    rest_gpu=wp.array(rest,dtype=wp.vec3,device=device)
    fixed_gpu=wp.array(fixed.astype(np.int32),dtype=int,device=device)
    driven_gpu=wp.array(driven.astype(np.int32),dtype=int,device=device)
    x_error=wp.zeros(n,dtype=wp.vec3,device=device)
    f_error=wp.zeros(n,dtype=wp.mat33,device=device)
    dims=(args.grid,)*3
    def step():
        wp.launch(zero_grid,dim=dims,inputs=[sim.mpm_state,sim.mpm_model],device=device)
        wp.launch(compute_stress_from_F_trial,dim=n,inputs=[sim.mpm_state,sim.mpm_model,args.dt],device=device)
        wp.launch(p2g_apic_with_stress,dim=n,inputs=[sim.mpm_state,sim.mpm_model,args.dt],device=device)
        wp.launch(grid_normalization_and_gravity,dim=dims,inputs=[sim.mpm_state,sim.mpm_model,args.dt],device=device)
        wp.launch(kernels.grid_constraints,dim=dims,inputs=[sim.mpm_state,sim.mpm_model,tick,args.dt,args.ramp,release_step,args.amplitude,.04,.16,0.],device=device)
        wp.launch(kernels.g2p_compensated,dim=n,inputs=[sim.mpm_state,sim.mpm_model,args.dt,x_error,f_error],device=device)
        wp.launch(kernels.particle_constraints,dim=n,inputs=[sim.mpm_state,rest_gpu,fixed_gpu,driven_gpu,tick,args.dt,args.ramp,release_step,args.amplitude,x_error],device=device)
        wp.launch(kernels.advance_tick,dim=1,inputs=[tick],device=device)
    # Compile before graph capture, then restore all dynamic fields.
    step();wp.synchronize()
    sim.mpm_state.particle_x.assign(rest)
    for arr in (sim.mpm_state.particle_v,sim.mpm_state.particle_C,sim.mpm_state.particle_F,sim.mpm_state.particle_stress):arr.zero_()
    wp.launch(set_mat33_to_identity,dim=n,inputs=[sim.mpm_state.particle_F_trial],device=device)
    x_error.zero_();f_error.zero_();tick.zero_();wp.synchronize()
    wp.capture_begin(device=device)
    for _ in range(args.batch):step()
    graph=wp.capture_end(device=device)
    assert int(tick.numpy()[0])==0
    times=[];positions=[];velocities=[];audits=[];release_written=False
    x_rest=rest.astype(np.float64)-offset
    def snapshot(s):
        assert int(tick.numpy()[0])==s
        # Derive the host simulator clock from executed device substeps.
        sim.time=s*args.dt
        raw_x=sim.mpm_state.particle_x.numpy();x=raw_x.astype(np.float64)-offset
        v=sim.mpm_state.particle_v.numpy();F=sim.mpm_state.particle_F_trial.numpy()
        determinant=np.linalg.det(F)
        assert np.isfinite(x).all() and np.isfinite(v).all() and np.isfinite(F).all()
        assert determinant.min()>.5 and determinant.max()<1.5, 'Unstable deformation gradient'
        assert np.linalg.norm(x-x_rest,axis=1).max()<.02, 'Unstable position'
        root_drift=np.linalg.norm(x[fixed]-x_rest[fixed],axis=1).max()
        assert root_drift<1e-7, 'Fixed particles moved'
        assert np.isclose(sim.mpm_state.particle_mass.numpy().sum(),.20544,rtol=1e-6)
        row=dict(step=s,time_s=sim.time,root_max_displacement_mm=float(root_drift*1000),
                 driven_mean_y_displacement_mm=float((x[driven,1]-x_rest[driven,1]).mean()*1000),
                 min_det_F=float(determinant.min()),max_det_F=float(determinant.max()),
                 max_speed_m_s=float(np.linalg.norm(v,axis=1).max()),kinetic_energy_J=float(.5*np.sum(m[:,None]*v*v)))
        times.append(sim.time);positions.append(x.astype(np.float32));velocities.append(v.copy());audits.append(row)
        if s==release_step:
            np.savez_compressed(out/'release.npz',point_id=np.arange(n,dtype=np.int64),x_rest=x_rest,
                x_release=x,v_release=v,mass_kg=m,volume_m3=volume,fixed_mask=fixed,driven_mask=driven,
                release_time_s=np.float64(sim.time),step_index=np.int64(s),F_release=F,
                simulation_to_object_translation_m=-offset,units=np.array('m, s, kg'))
        return row
    started=time.perf_counter();snapshot(0)
    print('START',json.dumps(dict(particles=n,steps=total_steps,dt=args.dt,CFL=wave_speed*args.dt/dx,release_step=release_step)),flush=True)
    for s in range(args.batch,total_steps+1,args.batch):
        wp.capture_launch(graph)
        if s%sample_stride==0 or s==release_step or s==total_steps:
            row=snapshot(s)
            if s==release_step:release_written=True
            if s%(sample_stride*5)==0 or s==total_steps:
                row['wall_seconds']=time.perf_counter()-started
                print(json.dumps(row),flush=True);dump(out/'progress.json',row)
    wp.synchronize()
    np.savez_compressed(out/'trajectory.npz',time_s=np.asarray(times),positions_m=np.stack(positions),velocities_m=np.stack(velocities))
    np.savez_compressed(out/'rest.npz',point_id=np.arange(n),x_rest=x_rest,mass_kg=m,volume_m3=volume,fixed_mask=fixed,driven_mask=driven)
    scene=dict(object_id='plastic_square_beam_120x40x40',source='procedural 3D volume particles; not photo-trained 3DGS',
        dimensions_m=sizes.tolist(),material=dict(E_Pa=E,density_kg_m3=rho,poisson_ratio=nu),total_mass_kg=float(m.sum()),
        axes='x length, y pluck, z thickness',units=dict(length='m',velocity='m/s',time='s',mass='kg'),
        coordinate_transform=dict(simulation_to_object_rotation=np.eye(3).tolist(),simulation_to_object_scale=1.,simulation_to_object_translation_m=(-offset).tolist(),velocity_rotation=np.eye(3).tolist(),velocity_scale=1.),
        object_bounds_m=[[-.06,-.02,-.02],[.06,.02,.02]],fixed_region='x=-0.06 face: all translations fixed',
        driven_region='x=+0.06 face: uniform +y translation, released at release_time_s',
        release_time_s=release_step*args.dt,release_step=release_step,release_state_timing='after last controlled substep, before first free substep',
        reference_state='zero-load, zero-gravity undeformed state',gravity_m_s2=[0.,0.,0.],
        ramp_time_s=args.ramp,hold_time_s=args.hold,amplitude_target_m=args.amplitude,
        video_start_time_s=0.,simulation_duration_s=total_steps*args.dt,particle_spacing_m=args.spacing,
        particle_grid_counts=counts.tolist(),mpm_grid_dx_m=dx,mpm_grid_count=args.grid,dt_s=args.dt,
        sample_dt_s=args.sample_dt,particle_count=n,elastic_wave_speed_m_s=wave_speed,elastic_CFL=wave_speed*args.dt/dx,
        solver='PhysGaussian elastic stress/P2G/grid kernels plus local compensated G2P, native Warp CUDA',
        adaptations=['Pure-elastic local G2P fork: Kahan position and deformation-gradient increments avoid float32 accumulation locking','CUDA graph batches with an executed-substep counter','local smooth quintic displacement controller','grid clamp at root plus exact fixed-face particle projection','driven-face particle projection only before release','nodal trapezoidal volume weights','zero gravity for FEM-compatible unloaded reference'],
        limitations=['Finite MPM grid and boundary interpolation approximate the FEM clamped face; stability does not prove FEM/MPM frequency equivalence','Procedural 3D particles, not a photographed reconstructed object','No contact solver or audio computed in this experiment','Original WSL CUDA rendering environment unavailable: HCS_E_SERVICE_NOT_AVAILABLE'],
        environment=dict(python=sys.version,warp=version('warp-lang'),numpy=np.__version__,device=str(wp.get_device(device))),
        source_hashes={str(f.relative_to(ROOT)):hashlib.sha256(f.read_bytes()).hexdigest() for f in [Path(__file__),source,SOURCE/'mpm_utils.py',SOURCE/'mpm_solver_warp.py']})
    dump(out/'scene.json',scene)
    checks=dict(passed=True,release_exported=release_written,executed_steps=int(tick.numpy()[0]),elapsed_s=time.perf_counter()-started,
                particle_count=n,total_mass_kg=float(m.sum()),audits=audits)
    if total_steps>=release_step:
        assert release_written
        assert abs(audits[times.index(release_step*args.dt)]['driven_mean_y_displacement_mm']-args.amplitude*1000)<.01
    dump(out/'simulation_checks.json',checks)
    print('COMPLETE',json.dumps({k:v for k,v in checks.items() if k!='audits'}),flush=True)

if __name__=='__main__':main()
