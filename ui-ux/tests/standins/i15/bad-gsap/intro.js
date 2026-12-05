import gsap from "gsap";

export function showList() {
  gsap.to(".note", { opacity: 1, duration: 0.3, ease: "power1.out", stagger: 0.05 });
}
