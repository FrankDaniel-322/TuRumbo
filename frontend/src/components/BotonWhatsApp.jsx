export default function BotonWhatsApp({ familia }) {
  const caminosTexto = Array.isArray(familia?.caminos)
    ? familia.caminos.map((item, idx) => `${idx + 1}. ${item}`).join("\n")
    : "";

  const mensaje = [
    familia?.titulo,
    familia?.por_que,
    caminosTexto ? `\n${caminosTexto}` : "",
    familia?.cierre,
  ]
    .filter(Boolean)
    .join("\n");

  const href = `https://wa.me/?text=${encodeURIComponent(mensaje)}`;

  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="btn btn-whatsapp"
    >
      Compartir por WhatsApp
    </a>
  );
}