import { motion, AnimatePresence } from "framer-motion";

export function List({ items }) {
  return (
    <AnimatePresence>
      {items.map((i) => (
        <motion.li key={i.id} layout exit={{ opacity: 0 }}>{i.name}</motion.li>
      ))}
      <motion.div animate={{ x: 10, opacity: 1 }}>Moves</motion.div>
      <motion.div animate={{ opacity: 1 }} transition={{ type: "spring" }}>Spring</motion.div>
      <motion.div variants={fade} animate="show">Variants</motion.div>
      {/* <motion.p animate={{ opacity: 1 }}>old fade</motion.p> */}
    </AnimatePresence>
  );
}
