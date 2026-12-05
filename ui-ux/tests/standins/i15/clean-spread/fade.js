import { gsap } from "gsap";

const base = { y: 12 };
// The spread may move the part, so the check cannot tell.
gsap.to(".card", { ...base, opacity: 1, duration: 0.3 });
