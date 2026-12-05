import Image from "next/image";
export function Card() {
  return (
    <div>
      <Image src="/cup.png" alt="Cup" width={200} height={200} />
      <Image src="/pot.png" alt="Pot" />
    </div>
  );
}
