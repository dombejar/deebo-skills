import { m } from "framer-motion";

export const Tip = () => (
  <m.div whileInView={{ opacity: 1 }} initial={{ opacity: 0 }}>
    Tip
  </m.div>
);
