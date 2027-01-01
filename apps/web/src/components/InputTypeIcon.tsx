import { AtSign, Globe, Image, Mail, Phone, User, type LucideIcon } from "lucide-react";

const icons: Record<string, LucideIcon> = {
  email: Mail,
  domain: Globe,
  username: AtSign,
  nickname: AtSign,
  name: User,
  phone: Phone,
  image: Image,
};

export function InputTypeIcon({
  type,
  size = 14,
  className,
}: {
  type: string;
  size?: number;
  className?: string;
}) {
  const Icon = icons[type] ?? Globe;
  return <Icon size={size} className={className} aria-hidden />;
}
