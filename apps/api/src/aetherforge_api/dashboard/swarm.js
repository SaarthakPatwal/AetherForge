// The slowly turning swarm on the start page. Decoration only; it carries no data.
const POINTS = 340;
const GOLDEN = Math.PI * (3 - Math.sqrt(5));
export function drawSwarm(canvas) {
    const context = canvas.getContext("2d");
    if (!context)
        return;
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const points = Array.from({ length: POINTS }, (_, index) => {
        const y = 1 - (2 * (index + 0.5)) / POINTS;
        const ring = Math.sqrt(1 - y * y);
        return { angle: index * GOLDEN, ring, y, bright: index % 9 === 0 };
    });
    const draw = (time) => {
        const { clientWidth: width, clientHeight: height } = canvas;
        if (width && height) {
            const scale = Math.min(devicePixelRatio, 2);
            if (canvas.width !== Math.round(width * scale) || canvas.height !== Math.round(height * scale)) {
                canvas.width = Math.round(width * scale);
                canvas.height = Math.round(height * scale);
            }
            context.setTransform(scale, 0, 0, scale, 0, 0);
            context.clearRect(0, 0, width, height);
            const radius = Math.min(width, height) * 0.4;
            const [cx, cy] = [width / 2, height / 2];
            const turn = time / 14000;
            for (const point of points) {
                const depth = Math.sin(point.angle + turn) * point.ring;
                const x = cx + Math.cos(point.angle + turn) * point.ring * radius;
                const y = cy + point.y * radius;
                const near = (depth + 1) / 2;
                if (point.bright) {
                    context.strokeStyle = `rgba(224, 113, 143, ${0.08 + near * 0.22})`;
                    context.beginPath();
                    context.moveTo(cx, cy);
                    context.quadraticCurveTo(cx + (x - cx) * 0.3, cy + (y - cy) * 0.75, x, y);
                    context.stroke();
                }
                context.fillStyle = point.bright
                    ? `rgba(224, 113, 143, ${0.4 + near * 0.6})`
                    : `rgba(243, 233, 235, ${0.12 + near * 0.68})`;
                context.beginPath();
                context.arc(x, y, (point.bright ? 1.5 : 0.8) + near * 0.7, 0, 2 * Math.PI);
                context.fill();
            }
            context.fillStyle = "#f3e9eb";
            context.beginPath();
            context.arc(cx, cy, 3, 0, 2 * Math.PI);
            context.fill();
        }
    };
    if (still) {
        new ResizeObserver(() => draw(0)).observe(canvas);
        return;
    }
    const loop = (time) => {
        // A hidden canvas has no size, so other pages cost nothing.
        draw(time);
        requestAnimationFrame(loop);
    };
    requestAnimationFrame(loop);
}
