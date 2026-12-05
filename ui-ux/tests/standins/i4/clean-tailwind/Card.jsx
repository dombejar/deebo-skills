import { motion } from "framer-motion";

// ease: "easeIn" was removed
export const Card = () => (
  <motion.div transition={{ duration: 0.2, ease: "easeOut" }} animate={{ opacity: 1 }} />
);
