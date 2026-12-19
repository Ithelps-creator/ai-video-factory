#include <math.h>
#include <stdint.h>

static float clamp(float x, float low, float high) {
    return fminf(high, fmaxf(low, x));
}

void shade(int pixels, const float *r, const float *cx, const float *sy,
           const float *grain, const float *rim, const float *halo,
           int rings, float inner, float pitch, float stroke, float disk_radius,
           const float *phase_x, const float *phase_y, const float *gap,
           const uint8_t *alive, float power, float lx, float ly,
           const float *color, uint8_t *rgb) {
    for (int i = 0; i < pixels; ++i) {
        float lane = (r[i]-inner)/pitch;
        int ring = (int)floorf(lane+.5f);
        float field = 0.f;
        float reflection = .76f + .24f*(cx[i]*lx+sy[i]*ly);
        if (ring >= 0 && ring < rings && alive[ring]) {
            float angle = cx[i]*phase_x[ring]+sy[i]*phase_y[ring];
            float edge = clamp((gap[ring]-angle)*r[i]*.60f+.40f, 0.f, 1.f);
            float distance = fabsf((lane-ring)*pitch - .23f);
            float core = clamp(stroke*.5f+.67f-distance, 0.f, 1.f);
            float glow = clamp(1.f-distance/pitch, 0.f, 1.f);
            // The dense preset has subpixel radial lanes. Use a lane-averaged
            // intensity so sampling never turns these into visible interference bands.
            float detail = clamp((pitch-1.f)/1.5f, 0.f, 1.f);
            float band = (1.f-detail)*.45f + detail*(.20f+.23f*glow+.26f*core);
            field = edge*band*reflection;
        }
        float disk = r[i] < disk_radius-2.f ? 1.f : 0.f;
        float rose = field*(.79f+power*1.03f)*grain[i];
        float glare = rim[i]*(.06f+power*.92f);
        float scatter = halo[i]*(.055f+power*.34f)*(1.f-.85f*disk);
        float base = grain[i]*(3.3f + disk*10.f);
        rgb[i*3] = (uint8_t)clamp(base + rose*color[0] + glare*255.f + scatter*210.f, 0.f, 255.f);
        rgb[i*3+1] = (uint8_t)clamp(base*.39f + rose*color[1] + glare*231.f + scatter*39.f, 0.f, 255.f);
        rgb[i*3+2] = (uint8_t)clamp(base*.67f + rose*color[2] + glare*237.f + scatter*73.f, 0.f, 255.f);
    }
}
