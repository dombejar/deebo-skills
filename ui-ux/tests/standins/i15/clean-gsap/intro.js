import gsap from "gsap";

export function slideList() {
  // gsap.to(".note", { opacity: 1 });
  gsap.to(".note", { opacity: 1, y: 0, duration: 0.3 });
  gsap.fromTo(".tag", { x: -10 }, { x: 0, opacity: 1 });
}
