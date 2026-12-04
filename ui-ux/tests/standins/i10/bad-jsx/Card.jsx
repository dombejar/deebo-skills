import { motion } from "framer-motion";

export function Card({ title }) {
  return (
    <motion.li initial={{ y: 20, opacity: 0 }} animate={{ y: 0, opacity: 1 }}>
      {title}
    </motion.li>
  );
}
