import { useLayoutEffect, useMemo, useRef, type MutableRefObject, type ReactNode } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Float } from "@react-three/drei";
import * as THREE from "three";

const BLUE = new THREE.Color("#398BFF");
const CYAN = new THREE.Color("#37D5F2");
const VIOLET = new THREE.Color("#9875FF");

function fibonacciSphere(n: number, r: number): THREE.Vector3[] {
  const pts: THREE.Vector3[] = [];
  const g = Math.PI * (3 - Math.sqrt(5));
  for (let i = 0; i < n; i++) {
    const y = 1 - (i / (n - 1)) * 2;
    const rad = Math.sqrt(1 - y * y);
    const t = g * i;
    pts.push(new THREE.Vector3(Math.cos(t) * rad * r, y * r * 0.62, Math.sin(t) * rad * r));
  }
  return pts;
}

/** The "database core": three glass platters, an inner cyan glow and a wireframe shell. */
function Core({ speed }: { speed: number }) {
  const shell = useRef<THREE.Mesh>(null);
  const rings = useRef<THREE.Group>(null);
  useFrame((_, dt) => {
    if (shell.current) { shell.current.rotation.y += dt * 0.15 * speed; shell.current.rotation.x += dt * 0.05 * speed; }
    if (rings.current) rings.current.rotation.z += dt * 0.12 * speed;
  });
  return (
    <group>
      {[-0.75, 0, 0.75].map((y, i) => (
        <group key={y} position={[0, y, 0]}>
          <mesh>
            <cylinderGeometry args={[1.25, 1.25, 0.5, 64, 1, true]} />
            <meshStandardMaterial color="#13213a" emissive={BLUE} emissiveIntensity={0.18 + i * 0.05} metalness={0.4} roughness={0.25}
              transparent opacity={0.55} side={THREE.DoubleSide} />
          </mesh>
          <mesh position={[0, 0.25, 0]} rotation={[-Math.PI / 2, 0, 0]}>
            <ringGeometry args={[1.18, 1.27, 64]} />
            <meshBasicMaterial color={CYAN} transparent opacity={0.85} />
          </mesh>
        </group>
      ))}
      <mesh>
        <sphereGeometry args={[0.55, 32, 32]} />
        <meshBasicMaterial color={CYAN} transparent opacity={0.35} />
      </mesh>
      <pointLight color={CYAN} intensity={6} distance={7} />
      <mesh ref={shell}>
        <icosahedronGeometry args={[2.25, 1]} />
        <meshBasicMaterial color={BLUE} wireframe transparent opacity={0.18} />
      </mesh>
      <group ref={rings}>
        <mesh rotation={[Math.PI / 2.4, 0.3, 0]}>
          <torusGeometry args={[3.1, 0.012, 8, 160]} />
          <meshBasicMaterial color={VIOLET} transparent opacity={0.7} />
        </mesh>
        <mesh rotation={[Math.PI / 1.7, -0.5, 0.4]}>
          <torusGeometry args={[3.6, 0.01, 8, 160]} />
          <meshBasicMaterial color={BLUE} transparent opacity={0.5} />
        </mesh>
      </group>
    </group>
  );
}

/** Data nodes (one instanced draw call) and their connections (one line-segments draw call). */
function Nodes({ speed }: { speed: number }) {
  const group = useRef<THREE.Group>(null);
  const inst = useRef<THREE.InstancedMesh>(null);
  const pts = useMemo(() => fibonacciSphere(46, 5.2), []);
  const lines = useMemo(() => {
    const segs: number[] = [];
    pts.forEach((p, i) => {
      const near = pts.map((q, j) => [p.distanceTo(q), j] as const).filter(([, j]) => j !== i).sort((a, b) => a[0] - b[0]).slice(0, 2);
      near.forEach(([, j]) => { if (j > i) segs.push(p.x, p.y, p.z, pts[j].x, pts[j].y, pts[j].z); });
      if (i % 6 === 0) segs.push(p.x, p.y, p.z, 0, 0, 0);
    });
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(segs, 3));
    return g;
  }, [pts]);
  useLayoutEffect(() => {
    {
      const m = new THREE.Matrix4();
      const c = new THREE.Color();
      pts.forEach((p, i) => {
        const s = 0.07 + (i % 5) * 0.022;
        m.makeScale(s, s, s).setPosition(p);
        inst.current?.setMatrixAt(i, m);
        inst.current?.setColorAt(i, c.copy(i % 3 === 0 ? CYAN : i % 3 === 1 ? BLUE : VIOLET));
      });
      if (inst.current) { inst.current.instanceMatrix.needsUpdate = true; if (inst.current.instanceColor) inst.current.instanceColor.needsUpdate = true; }
    }
  }, [pts]);
  useFrame((_, dt) => { if (group.current) group.current.rotation.y -= dt * 0.06 * speed; });
  return (
    <group ref={group}>
      <instancedMesh ref={inst} args={[undefined, undefined, pts.length]}>
        <sphereGeometry args={[1, 12, 12]} />
        <meshBasicMaterial toneMapped={false} />
      </instancedMesh>
      <lineSegments geometry={lines}>
        <lineBasicMaterial color="#398BFF" transparent opacity={0.22} />
      </lineSegments>
    </group>
  );
}

/** ~2,000 particles in a flattened disc, one Points draw call, rotating as a whole. */
function Particles({ speed, count = 2000 }: { speed: number; count?: number }) {
  const ref = useRef<THREE.Points>(null);
  const geo = useMemo(() => {
    const p = new Float32Array(count * 3);
    const col = new Float32Array(count * 3);
    const c = new THREE.Color();
    for (let i = 0; i < count; i++) {
      const r = 3 + Math.pow(Math.random(), 0.7) * 11;
      const a = Math.random() * Math.PI * 2;
      p.set([Math.cos(a) * r, (Math.random() - 0.5) * (1.2 + r * 0.12), Math.sin(a) * r], i * 3);
      c.copy(BLUE).lerp(Math.random() > 0.5 ? CYAN : VIOLET, Math.random());
      col.set([c.r, c.g, c.b], i * 3);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(p, 3));
    g.setAttribute("color", new THREE.BufferAttribute(col, 3));
    return g;
  }, [count]);
  useFrame((_, dt) => { if (ref.current) ref.current.rotation.y += dt * 0.025 * speed; });
  return (
    <points ref={ref} geometry={geo}>
      <pointsMaterial size={0.045} vertexColors transparent opacity={0.85} sizeAttenuation depthWrite={false} />
    </points>
  );
}

/** On wide screens the universe sits to the right so the headline reads over open space; centred on narrow screens. */
function Stage({ children }: { children: ReactNode }) {
  const width = useThree((st) => st.size.width);
  const x = width >= 1100 ? 4.2 : width >= 800 ? 2.4 : 0;
  return <group position={[x, 0, 0]}>{children}</group>;
}

/** Camera rig: cursor parallax + scroll dolly, both damped (no jumps). */
function Rig({ scroll, reduced }: { scroll: MutableRefObject<number>; reduced: boolean }) {
  const { camera, pointer } = useThree();
  const target = useMemo(() => new THREE.Vector3(), []);
  useFrame((_, dt) => {
    const s = scroll.current;
    target.set(reduced ? 0 : pointer.x * 1.4, 1.2 + (reduced ? 0 : pointer.y * 0.8) - s * 2.5, 11.5 - s * 4);
    camera.position.x = THREE.MathUtils.damp(camera.position.x, target.x, 3, dt);
    camera.position.y = THREE.MathUtils.damp(camera.position.y, target.y, 3, dt);
    camera.position.z = THREE.MathUtils.damp(camera.position.z, target.z, 3, dt);
    camera.lookAt(0, -s * 1.5, 0);
  });
  return null;
}

export default function Universe({ scroll, reduced = false }: { scroll: MutableRefObject<number>; reduced?: boolean }) {
  const speed = reduced ? 0 : 1;
  return (
    <Canvas dpr={[1, 1.75]} camera={{ position: [0, 1.2, 11.5], fov: 45 }} gl={{ antialias: true, alpha: true, powerPreference: "high-performance" }}
      frameloop={reduced ? "demand" : "always"} aria-hidden>
      <ambientLight intensity={0.5} />
      <directionalLight position={[5, 8, 5]} intensity={1.2} color="#9cc8ff" />
      <Stage>
        <Float speed={reduced ? 0 : 1.2} rotationIntensity={0.25} floatIntensity={0.6}>
          <Core speed={speed} />
        </Float>
        <Nodes speed={speed} />
        <Particles speed={speed} />
      </Stage>
      <Rig scroll={scroll} reduced={reduced} />
    </Canvas>
  );
}
