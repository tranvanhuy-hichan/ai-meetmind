"use client";

import { useEffect, useState } from "react";
import QRCode from "qrcode";
import type { useGuests } from "@/features/guests/useGuests";

/** The QR code for people who have no account. */
export function GuestInvite({ guests }: { guests: ReturnType<typeof useGuests> }) {
  const { code } = guests;
  const [image, setImage] = useState("");
  const [isCopied, setIsCopied] = useState(false);
  const link = code ? `${window.location.origin}/khach/${code}` : "";

  useEffect(() => {
    if (link === "") return;
    QRCode.toDataURL(link, { width: 440, margin: 2 }).then(setImage).catch(() => setImage(""));
  }, [link]);

  async function copy() {
    await navigator.clipboard.writeText(link);
    setIsCopied(true);
  }

  return (
    <section className="pp-section">
      <div className="pp-title">Khách không cần tài khoản</div>
      {code === null ? (
        <button type="button" className="btn sm" onClick={guests.openLink}>Mời bằng mã QR</button>
      ) : (
        <div className="guest-invite">
          {image !== "" && <img src={image} alt="Mã QR để khách vào phòng" />}
          <p className="muted small">Khách quét mã, nhập tên rồi chờ bạn đồng ý.</p>
          <div className="row">
            <button type="button" className="btn sm" onClick={copy}>{isCopied ? "Đã chép" : "Chép đường dẫn"}</button>
            <button type="button" className="btn sm ghost danger" onClick={guests.closeLink}>Tắt mã</button>
          </div>
        </div>
      )}
      {guests.error !== "" && <p className="notice warn" role="alert">{guests.error}</p>}
    </section>
  );
}
