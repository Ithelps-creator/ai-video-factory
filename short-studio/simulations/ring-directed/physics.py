"""Deterministic planar dynamics. Lengths are in 1080-wide canvas pixels."""
from dataclasses import dataclass
from math import atan2, cos, hypot, pi, sin, sqrt
import numpy as np

TAU = 2*pi
EPS = 1e-8


@dataclass
class Settings:
    ring_overrides: tuple = ()
    seed: int = 51
    rings: int = 2000
    inner: float = 249
    chamber: float = 355
    chamber_restitution: float = .83
    orientation: float = pi/2
    width_jitter: float = .036
    edge_jitter: float = .036
    ripple: float = .27
    pitch: float = 4.5
    stroke: float = 1.65
    pellet: float = 7.4
    spin: float = .47
    gap: float = .49
    gap_distribution: str = "bands"
    band_rings: int = 85
    band_offset: float = 2.9
    band_jitter: float = .14
    band_spin_delta: float = 0.
    background_color: tuple = (9, 3, 6)
    spring: float = 12.0
    feed_response: float = 16
    feed_limit: float = 700
    restitution: float = .98
    gravity: float = 100
    drag: float = .025
    clutch: bool = True
    outward_only: bool = True
    field_radius: float = 230
    field_stiffness: float = 55
    guide_visible: bool = True
    glow: float = 1.0
    audio_gain: float = 4.3
    air_drag: float = .00035
    step_hz: int = 960
    balls: tuple = ((-35, -70, 735, -275),)
    arc_color: tuple = (246, 30, 91)
    pellet_colors: tuple = ((255, 118, 208), (103, 255, 234))


@dataclass
class Ball:
    x: float
    y: float
    vx: float
    vy: float


@dataclass(frozen=True)
class Event:
    time: float
    kind: str
    ball: int
    ring: int
    x: float
    y: float
    strength: float
    radius: float | None = None
    radial_speed: float | None = None


def radial_roots(x, y, vx, vy, radius, rate):
    """Times at which a moving point intersects a linearly moving circle."""
    a = vx*vx + vy*vy - rate*rate
    b = x*vx + y*vy - radius*rate
    c = x*x + y*y - radius*radius
    disc = b*b - a*c
    if abs(a) < EPS:
        return (-c/(2*b),) if abs(b) > EPS else ()
    if disc < 0:
        return ()
    q = -b - sqrt(disc) if b >= 0 else -b + sqrt(disc)
    if abs(q) < EPS:
        return (-b/a,)
    return tuple(sorted((q/a, c/q)))


class World:
    def __init__(self, config):
        self.c = config
        if (config.rings < 1 or config.step_hz < 120 or config.pellet <= 0
                or config.stroke <= 0 or config.pitch <= config.stroke
                or config.inner <= config.pellet + config.stroke/2
                or not 0 < config.gap < pi or not config.balls
                or not 0 <= config.restitution <= 1
                or min(config.feed_limit, config.feed_response, config.drag, config.air_drag,
                       config.band_jitter, config.edge_jitter, config.width_jitter) < 0):
            raise ValueError("invalid simulation geometry or coefficients")
        if not config.outward_only:
            raise ValueError("V13 requires outward escape clearance.")
        outer = config.inner + config.pitch*(config.rings-1)
        fastest = abs(config.spin)+abs(config.band_spin_delta)
        chord_error = (outer*fastest**2+2*config.feed_limit*fastest)/(8*config.step_hz**2)
        if chord_error > .01:
            raise ValueError("Rotating endpoint sweep exceeds 0.01 px error. Increase step_hz.")
        self.balls = [Ball(*initial) for initial in config.balls]
        rng = np.random.default_rng(config.seed)
        idx = np.arange(config.rings)
        if config.gap_distribution == "bands":
            if config.band_rings < 1:
                raise ValueError("band_rings must be positive.")
            band = idx//config.band_rings
            centers = (band%2)*config.band_offset + rng.uniform(
                -config.band_jitter, config.band_jitter, int(band[-1])+1)[band]
        elif config.gap_distribution == "aligned":
            centers = np.zeros_like(idx)
        else:
            raise ValueError("gap_distribution must be bands or aligned.")
        self.phase = (config.orientation + centers + config.ripple*np.sin(idx*.051)
                      + rng.normal(0, config.edge_jitter, config.rings)).tolist()
        self.spin = (config.spin + (idx//config.band_rings%2 if config.gap_distribution == "bands"
                                    else np.zeros_like(idx))*config.band_spin_delta).tolist()
        self.half = np.clip(config.gap + .16*np.sin(idx*.043)
                            + rng.normal(0, config.width_jitter, config.rings), .13, pi-.15).tolist()

        for ring, phase, spin, half in config.ring_overrides:
            if not 0 <= ring < config.rings:
                raise ValueError("Invalid ring index")
            if not .13 <= half <= pi-.15:
                raise ValueError("Invalid gap width")
            if not all(np.isfinite(v) for v in (phase, spin, half)):
                raise ValueError("Non-finite ring control")
            self.phase[ring] = phase
            self.spin[ring] = spin
            self.half[ring] = half

        fastest = max(map(abs, self.spin))
        error = (outer*fastest**2 +
                 2*config.feed_limit*fastest) / (
                 8*config.step_hz**2)
        if error > .01:
            raise ValueError("Unsafe ring rotation")

        self.alive = [True]*config.rings
        self.remaining = config.rings
        self.front = 0
        self.feed = 0.
        self.tick = 0
        self.events = []
        self.max_speed = 0.
        self.motion = []
        self.record_motion = False
        self.clutch_ticks = 0
        self.max_step_displacement = 0.
        self.collision_iterations = 0
        self.crossings = set()
        self.audit_geometry = False
        self.maximum_step_overlap = 0.
        self.maximum_trapped_radius = 0.
        self.maximum_trapped_x = 0.
        self.maximum_trapped_y = 0.
        self.maximum_trapped_speed = 0.

    def radius(self, ring):
        return self.c.inner + ring*self.c.pitch - self.feed

    def in_gap(self, ring, x, y, t):
        delta = atan2(y, x) - self.phase[ring] - self.spin[ring]*t
        return cos(delta) > cos(self.half[ring])

    def candidates(self, ball, dt, rate):
        c = self.c
        radial = hypot(ball.x, ball.y)
        reach = c.pellet + c.stroke/2 + (hypot(ball.vx, ball.vy) + abs(rate))*dt
        base = c.inner-self.feed
        first = max(0, int((radial-reach-base)//c.pitch))
        last = min(c.rings-1, int((radial+reach-base)//c.pitch))
        return (i for i in range(first, last+1) if self.alive[i])

    def penetration(self, ball, t):
        """Check against true curved faces and exact endpoint positions."""
        clearance = self.c.pellet+self.c.stroke/2
        distance = hypot(ball.x, ball.y)
        overlap = 0.
        for ring in self.candidates(ball, 0., 0.):
            radius = self.radius(ring)
            separation = abs(radius-distance)
            if separation >= clearance:
                continue
            if self.in_gap(ring, ball.x, ball.y, t):
                phase = self.phase[ring]+self.spin[ring]*t
                separation = min(hypot(ball.x-radius*cos(phase+side*self.half[ring]),
                                       ball.y-radius*sin(phase+side*self.half[ring])) for side in (-1, 1))
            overlap = max(overlap, clearance-separation)
        return overlap

    def ring_hits(self, ball, ring, t, dt, rate):
        c = self.c
        radius = self.radius(ring)
        clearance = c.pellet+c.stroke/2
        x, y, vx, vy = ball.x, ball.y, ball.vx, ball.vy
        for side in (-1, 1):
            for at in radial_roots(x, y, vx, vy, radius+side*clearance, rate):
                if not -EPS <= at <= dt:
                    continue
                px, py = x+vx*at, y+vy*at
                angle = atan2(py, px)
                nx, ny = cos(angle), sin(angle)
                if side*(vx*nx+vy*ny-rate) < -EPS and not self.in_gap(ring, px, py, t+at):
                    yield max(0., at), "face", nx*side, ny*side, rate*nx, rate*ny
        for side in (-1, 1):
            angle = self.phase[ring] + self.spin[ring]*t + side*self.half[ring]
            ex, ey = radius*cos(angle), radius*sin(angle)
            end_angle = angle+self.spin[ring]*dt
            end_radius = radius+rate*dt
            # Chord sweep of each endpoint over the microstep.
            ux = (end_radius*cos(end_angle)-ex)/dt
            uy = (end_radius*sin(end_angle)-ey)/dt
            for at in radial_roots(x-ex, y-ey, vx-ux, vy-uy, clearance, 0.):
                if not -EPS <= at <= dt:
                    continue
                dx, dy = x-ex+(vx-ux)*at, y-ey+(vy-uy)*at
                nx, ny = dx/clearance, dy/clearance
                if (vx-ux)*nx+(vy-uy)*ny < -EPS:
                    yield max(0., at), "cap", nx, ny, ux, uy
        # Record passage through the open centerline before accepting outer clearance.
        for at in radial_roots(x, y, vx, vy, radius, rate):
            if not -EPS <= at <= dt:
                continue
            px, py = x+vx*at, y+vy*at
            rad = radius+rate*at
            outward = (px*vx+py*vy)/rad
            if outward-rate < -EPS:
                yield max(0., at), "return", 0., 0., 0., 0.
            elif outward > max(rate, EPS) and self.in_gap(ring, px, py, t+at):
                angle = self.phase[ring]+self.spin[ring]*(t+at)
                nearest = min(hypot(px-rad*cos(angle+side*self.half[ring]),
                                    py-rad*sin(angle+side*self.half[ring])) for side in (-1, 1))
                if nearest >= clearance-EPS:
                    yield max(0., at), "cross", 0., 0., 0., 0.
        for at in radial_roots(x, y, vx, vy, radius+clearance, rate):
            if not -EPS <= at <= dt:
                continue
            px, py = x+vx*at, y+vy*at
            nx, ny = px/hypot(px, py), py/hypot(px, py)
            if vx*nx+vy*ny > max(rate, EPS):
                yield max(0., at), "pass", nx, ny, 0., 0.

    def step(self):
        c = self.c
        dt = 1/c.step_hz
        leftover = dt
        t = self.tick*dt
        before = [(b.x, b.y) for b in self.balls]
        for ball in self.balls:
            damping = c.drag + c.air_drag*hypot(ball.vx, ball.vy)
            radial = hypot(ball.x, ball.y)
            stiffness = c.spring + c.field_stiffness*max(0., radial-c.field_radius)/max(radial, EPS)
            before_velocity = ball.vx, ball.vy
            ball.vx += (-stiffness*ball.x-damping*ball.vx)*dt
            ball.vy += (-stiffness*ball.y-damping*ball.vy+c.gravity)*dt
            if self.record_motion:
                self.motion.append((t, "field", ball.x, ball.y, *before_velocity, ball.vx, ball.vy,
                                    stiffness, damping, 0., 0.))
        # Each lost arc releases one pitch of inward travel in the loaded stack.
        target = self.front*c.pitch
        rate = -min(c.feed_limit, c.feed_response*(target-self.feed))
        # A clearance interlock unloads the radial drive before it can hit a ball.
        # The rings still rotate; their curved faces have only tangential rotation.
        for iteration in range(64):
            if leftover <= EPS:
                break
            if c.clutch and rate and any(
                kind in {"face", "cap"}
                for ball in self.balls
                for ring in self.candidates(ball, leftover, rate)
                for _, kind, *_ in self.ring_hits(ball, ring, t, leftover, rate)
            ):
                rate = 0.
                self.clutch_ticks += 1
            hit = None
            for i, ball in enumerate(self.balls):
                for j in self.candidates(ball, leftover, rate):
                    for collision in self.ring_hits(ball, j, t, leftover, rate):
                        kind = collision[1]
                        through = (i, j) in self.crossings
                        if ((kind in {"pass", "return"} and not through)
                                or (kind == "cross" and through)):
                            continue
                        candidate = (*collision, i, j)
                        if hit is None or candidate < hit:
                            hit = candidate
                if c.chamber:
                    for at in radial_roots(ball.x, ball.y, ball.vx, ball.vy, c.chamber-c.pellet, 0):
                        if -EPS <= at <= leftover:
                            x, y = ball.x+ball.vx*at, ball.y+ball.vy*at
                            scale = c.pellet-c.chamber
                            nx, ny = x/scale, y/scale
                            if ball.vx*nx+ball.vy*ny < -EPS:
                                candidate = (max(0., at), "wall", nx, ny, 0., 0., i, -1)
                                if hit is None or candidate < hit:
                                    hit = candidate
                for j in range(i):
                    other = self.balls[j]
                    dx, dy = ball.x-other.x, ball.y-other.y
                    dvx, dvy = ball.vx-other.vx, ball.vy-other.vy
                    for at in radial_roots(dx, dy, dvx, dvy, 2*c.pellet, 0):
                        if -EPS <= at <= leftover:
                            nx, ny = (dx+dvx*at)/(2*c.pellet), (dy+dvy*at)/(2*c.pellet)
                            if dvx*nx+dvy*ny < -EPS:
                                candidate = (max(0., at), "pair", nx, ny, other.vx, other.vy, i, j)
                                if hit is None or candidate < hit:
                                    hit = candidate
            travel = leftover if hit is None else hit[0]
            for ball in self.balls:
                ball.x += ball.vx*travel
                ball.y += ball.vy*travel
                speed = hypot(ball.vx, ball.vy)
                self.max_speed = max(self.max_speed, speed)
                if self.remaining:
                    self.maximum_trapped_speed = max(self.maximum_trapped_speed, speed)
            self.feed -= rate*travel
            t += travel
            leftover -= travel
            if hit is None:
                break
            _, kind, nx, ny, ux, uy, i, j = hit
            if kind == "cross":
                self.crossings.add((i, j))
                continue
            if kind == "return":
                self.crossings.discard((i, j))
                continue
            ball = self.balls[i]
            strength = abs((ball.vx-ux)*nx+(ball.vy-uy)*ny)
            velocity = ball.vx, ball.vy
            if kind == "pass":
                self.crossings.difference_update((index, j) for index in range(len(self.balls)))
                self.alive[j] = False
                self.remaining -= 1
                while self.front < c.rings and not self.alive[self.front]:
                    self.front += 1
            else:
                bounce = c.chamber_restitution if kind == "wall" else c.restitution
                impulse = -(1+bounce)*((ball.vx-ux)*nx+(ball.vy-uy)*ny)
                if kind == "pair":
                    impulse /= 2
                    self.balls[j].vx -= impulse*nx
                    self.balls[j].vy -= impulse*ny
                ball.vx += impulse*nx
                ball.vy += impulse*ny
            if self.record_motion:
                self.motion.append((t, kind, ball.x, ball.y, *velocity, ball.vx, ball.vy, nx, ny, ux, uy))
            self.events.append(Event(t, kind, i, j, ball.x, ball.y, strength,
                                     self.radius(j) if j >= 0 else None,
                                     velocity[0]*nx+velocity[1]*ny if kind == "pass" else None))
        else:
            raise RuntimeError(f"contact solver made insufficient progress at {t:.6f}s")
        self.collision_iterations = max(self.collision_iterations, iteration+1)
        for ball, (x, y) in zip(self.balls, before):
            self.max_step_displacement = max(self.max_step_displacement, hypot(ball.x-x, ball.y-y))
        self.tick += 1
        if self.audit_geometry and self.remaining:
            for ball in self.balls:
                self.maximum_step_overlap = max(self.maximum_step_overlap, self.penetration(ball, self.tick*dt))
                self.maximum_trapped_radius = max(self.maximum_trapped_radius, hypot(ball.x, ball.y))
                self.maximum_trapped_x = max(self.maximum_trapped_x, abs(ball.x))
                self.maximum_trapped_y = max(self.maximum_trapped_y, abs(ball.y))
            if self.maximum_step_overlap > .01:
                raise RuntimeError(f"Ring penetration {self.maximum_step_overlap:.6f} px at {self.tick*dt:.6f}s")
