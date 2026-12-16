import Link from "next/link";
import Image from "next/image";
import Counter from "./counter";

export default function Home() {
  return (
    <main>
      <h1>Home</h1>
      <Counter />
      <Image src="/logo.png" alt="Logo" width={64} height={64} />
      <p><Link href="/sources/en/damage/">Damage policy</Link></p>
      <p><Link href="/about/">About</Link></p>
    </main>
  );
}
