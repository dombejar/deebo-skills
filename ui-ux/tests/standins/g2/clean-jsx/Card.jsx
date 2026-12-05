import Image from "next/image";
export function Card({ w, h }) {
  return (
    <div>
      <img src="/cup.png" alt="Cup" width={w} height={h} />
      <img src="/pot.png" alt="Pot" style={{ width: 80, height: 80 }} />
      <Image src="/tea.png" alt="Tea" fill />
      <Image src="/jar.png" alt="Jar" width={40} height={40} />
    </div>
  );
}
