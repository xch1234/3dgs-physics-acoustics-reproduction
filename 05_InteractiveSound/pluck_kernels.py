"""Local constraints and precision adapter for the pure-elastic pluck.

Stress, P2G and grid update remain upstream. g2p_compensated is copied from
PhysGaussian mpm_utils.g2p; only x/F accumulation has been compensated.
"""
import warp as wp
from warp_utils import MPMStateStruct, MPMModelStruct
from mpm_utils import compute_dweight, update_cov

@wp.func
def displacement(t: float, ramp: float, amplitude: float):
    s = wp.min(wp.max(t / ramp, 0.0), 1.0)
    return amplitude * (10.0*s*s*s - 15.0*s*s*s*s + 6.0*s*s*s*s*s)

@wp.func
def drive_velocity(t: float, ramp: float, amplitude: float):
    s = wp.min(wp.max(t / ramp, 0.0), 1.0)
    return amplitude/ramp * (30.0*s*s - 60.0*s*s*s + 30.0*s*s*s*s)

@wp.kernel
def grid_constraints(state: MPMStateStruct, model: MPMModelStruct,
                     tick: wp.array(dtype=int), dt: float, ramp: float,
                     release_step: int, amplitude: float, root_x: float,
                     tip_x: float, damping_rate: float):
    i,j,k = wp.tid()
    x = float(i) * model.dx
    velocity = state.grid_v_out[i,j,k] * wp.exp(-damping_rate*dt)
    if x <= root_x + 0.0000001:
        velocity = wp.vec3(0.0,0.0,0.0)
    elif tick[0] < release_step and x >= tip_x - 0.0000001:
        velocity = wp.vec3(0.0,drive_velocity((float(tick[0])+0.5)*dt,ramp,amplitude),0.0)
    state.grid_v_out[i,j,k] = velocity

@wp.kernel
def particle_constraints(state: MPMStateStruct, rest: wp.array(dtype=wp.vec3),
                         fixed: wp.array(dtype=int), driven: wp.array(dtype=int),
                         tick: wp.array(dtype=int), dt: float, ramp: float,
                         release_step: int, amplitude: float,
                         x_error: wp.array(dtype=wp.vec3)):
    p = wp.tid()
    if fixed[p] == 1:
        state.particle_x[p] = rest[p]
        x_error[p] = wp.vec3(0.0)
        state.particle_v[p] = wp.vec3(0.0,0.0,0.0)
        state.particle_C[p] = wp.mat33(0.0)
    elif driven[p] == 1 and tick[0] < release_step:
        x_error[p] = wp.vec3(0.0)
        t = (float(tick[0])+1.0)*dt
        state.particle_x[p] = rest[p] + wp.vec3(0.0,displacement(t,ramp,amplitude),0.0)
        state.particle_v[p] = wp.vec3(0.0,drive_velocity(t,ramp,amplitude),0.0)

@wp.kernel
def advance_tick(tick: wp.array(dtype=int)):
    tick[0] = tick[0] + 1


@wp.kernel
def g2p_compensated(state: MPMStateStruct, model: MPMModelStruct, dt: float,
                    x_error: wp.array(dtype=wp.vec3),
                    f_error: wp.array(dtype=wp.mat33)):
    p = wp.tid()
    if state.particle_selection[p] == 0:
        grid_pos = state.particle_x[p] * model.inv_dx
        base_pos_x = wp.int(grid_pos[0] - 0.5)
        base_pos_y = wp.int(grid_pos[1] - 0.5)
        base_pos_z = wp.int(grid_pos[2] - 0.5)
        fx = grid_pos - wp.vec3(
            wp.float(base_pos_x), wp.float(base_pos_y), wp.float(base_pos_z)
        )
        wa = wp.vec3(1.5) - fx
        wb = fx - wp.vec3(1.0)
        wc = fx - wp.vec3(0.5)
        w = wp.mat33(
            wp.cw_mul(wa, wa) * 0.5,
            wp.vec3(0.0, 0.0, 0.0) - wp.cw_mul(wb, wb) + wp.vec3(0.75),
            wp.cw_mul(wc, wc) * 0.5,
        )
        dw = wp.mat33(fx - wp.vec3(1.5), -2.0 * (fx - wp.vec3(1.0)), fx - wp.vec3(0.5))
        new_v = wp.vec3(0.0, 0.0, 0.0)
        new_C = wp.mat33(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
        new_F = wp.mat33(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
        for i in range(0, 3):
            for j in range(0, 3):
                for k in range(0, 3):
                    ix = base_pos_x + i
                    iy = base_pos_y + j
                    iz = base_pos_z + k
                    dpos = wp.vec3(wp.float(i), wp.float(j), wp.float(k)) - fx
                    weight = w[0, i] * w[1, j] * w[2, k]  # tricubic interpolation
                    grid_v = state.grid_v_out[ix, iy, iz]
                    new_v = new_v + grid_v * weight
                    new_C = new_C + wp.outer(grid_v, dpos) * (
                        weight * model.inv_dx * 4.0
                    )
                    dweight = compute_dweight(model, w, dw, i, j, k)
                    new_F = new_F + wp.outer(grid_v, dweight)

        state.particle_v[p] = new_v
        # Kahan accumulation retains sub-ULP slow-motion increments.
        x0 = state.particle_x[p]
        dx = dt * new_v - x_error[p]
        x1 = x0 + dx
        x_error[p] = (x1 - x0) - dx
        state.particle_x[p] = x1
        state.particle_C[p] = new_C
        I33 = wp.mat33(1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0)
        # Pure elastic experiment: F equals the previous F_trial.
        # Avoid rounding I + tiny diagonal increments before multiplication.
        f0 = state.particle_F[p]
        df = dt * (new_F * f0) - f_error[p]
        F_tmp = f0 + df
        f_error[p] = (F_tmp - f0) - df
        state.particle_F_trial[p] = F_tmp

        if model.update_cov_with_F:
            update_cov(state, p, new_F, dt)


# compute (Kirchhoff) stress = stress(returnMap(F_trial))
