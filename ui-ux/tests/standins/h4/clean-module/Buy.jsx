import styles from "./Buy.module.css";
import { Button } from "./Button";

export function Buy() {
  return (
    <div>
      <button className={styles.btn}>Buy</button>
      <Button>Save for later</Button>
    </div>
  );
}
