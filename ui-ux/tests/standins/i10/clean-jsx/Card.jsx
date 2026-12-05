import { motion, useReducedMotion } from "framer-motion";

export function Card({ title }) {
  const calm = useReducedMotion();
  return (
    <motion.li initial={{ y: calm ? 0 : 20, opacity: 0 }} animate={{ y: 0, opacity: 1 }}>
      {title}
    </motion.li>
  );
}
