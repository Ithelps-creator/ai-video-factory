#include <math.h>
#include <stdint.h>

static float clamp(float x, float low, float high) {
    return fminf(high, fmaxf(low, x));
}

void shade(int pixels, const float *r, const float *cx, const float *sy,
           const float *grain, const float *rim, const float *halo,
           int rings, float inner, float pitch, float stroke, float disk_radius,
           const float *phase_x, const float *phase_y, const float *gap_cos,
           const float *gap_sin, const uint8_t *alive, float power, float pixel,
           const float *color, const float *background, uint8_t *rgb) {
    // Integrate a whole number of lanes when the preview undersamples their pitch.
    // This removes false low-frequency bands without relocating an arc or its cap.
    if (pixel > pitch) pixel = ceilf(pixel/pitch)*pitch;
    const int reach = (int)ceilf((stroke + pixel)/(2.f*pitch));
    for (int i = 0; i < pixels; ++i) {
        float lane = (r[i]-inner)/pitch;
        int nearest = (int)floorf(lane+.5f);
        float coverage = 0.f;
        float interior = r[i] < disk_radius ? 1.f : 0.f;
        for (int ring = nearest-reach; ring <= nearest+reach; ++ring) {
            if (ring < 0 || ring >= rings || !alive[ring]) continue;
            float radial = fabsf((lane-ring)*pitch);
            if (radial >= .5f*(stroke+pixel)) continue;
            float angle = cx[i]*phase_x[ring]+sy[i]*phase_y[ring];
            float distance = radial;
            if (angle > gap_cos[ring]) {
                // Rounded endpoints use the same arc and stroke geometry as physics.
                float cross = sy[i]*phase_x[ring]-cx[i]*phase_y[ring];
                float sn = copysignf(gap_sin[ring], cross);
                float dx = cx[i]-(phase_x[ring]*gap_cos[ring]-phase_y[ring]*sn);
                float dy = sy[i]-(phase_y[ring]*gap_cos[ring]+phase_x[ring]*sn);
                float radius = inner+ring*pitch;
                distance = sqrtf(radial*radial+r[i]*radius*(dx*dx+dy*dy));
            }
            coverage += clamp((.5f*(stroke+pixel)-distance)/pixel, 0.f,
                              fminf(stroke/pixel, 1.f));
        }
        coverage = clamp(coverage, 0.f, 1.f);
        float field = coverage*(.72f+power*.55f)*grain[i];
        float glint = coverage*rim[i]*power*.36f;
        float scatter = coverage*halo[i]*power*.12f;
        for (int channel = 0; channel < 3; ++channel) {
            float base = background[channel]*grain[i] + interior*color[channel]*.017f;
            rgb[i*3+channel] = (uint8_t)clamp(base + (field+scatter)*color[channel]
                                             + glint*245.f, 0.f, 255.f);
        }
    }
}
