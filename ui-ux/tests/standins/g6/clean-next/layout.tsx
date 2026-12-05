import { Inter } from "next/font/google";
const inter = Inter({ subsets: ["latin"] });
export default function Layout({ children }) {
  return <html className={inter.className}><body>{children}</body></html>;
}
