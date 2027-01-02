"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { DetailsForm } from "@/components/fashion/DetailsForm";
import { PhotoPicker } from "@/components/fashion/PhotoPicker";
import { PrivatePhoto } from "@/components/fashion/PrivatePhoto";
import { Wardrobe } from "@/components/fashion/Wardrobe";
import {
  deleteProfile, getOptions, getProfile, message, setProfilePhoto, type Item, type Options, type Profile,
} from "@/lib/fashion";
import styles from "../../fashion.module.css";

export default function ProfilePage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [profile, setProfile] = useState<Profile | null>(null);
  const [items, setItems] = useState<Item[]>([]);
  const [options, setOptions] = useState<Options | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);

  useEffect(() => {
    Promise.all([getProfile(id), getOptions()])
      .then(([found, choices]) => {
        setProfile(found);
        setItems(found.wardrobe);
        setOptions(choices);
      })
      .catch((e) => setError(message(e)));
  }, [id]);

  async function photo(file: File) {
    setUploading(true);
    setError(null);
    try {
      setProfile(await setProfilePhoto(id, file));
    } catch (err) {
      setError(message(err));
    } finally {
      setUploading(false);
    }
  }

  async function remove() {
    if (!profile || !window.confirm(`Delete ${profile.name}'s profile, photos and wardrobe? This can't be undone.`)) return;
    try {
      await deleteProfile(id);
      router.replace("/fashion");
    } catch (err) {
      setError(message(err));
    }
  }

  const alert = error && (
    <p className="notice" role="alert">
      {error}
    </p>
  );

  if (!profile || !options) {
    return alert || <p className="muted">Loading…</p>;
  }

  return (
    <>
      <p>
        <Link href="/fashion" className="text-button">
          ← All profiles
        </Link>
      </p>
      <h1 className={styles.title}>{profile.name}</h1>
      {alert}
      <p>
        <Link href={`/fashion/profiles/${id}/style`} className="primary">
          Style me: suggest an outfit
        </Link>
      </p>

      <section className={styles.card}>
        <h2 className={styles.heading}>Full-length photo</h2>
        <p className="muted">
          Stand facing the camera, head to feet in the picture, in good light and fitted clothes. Only you can see it.
        </p>
        <PrivatePhoto
          path={`/profiles/${id}/photo`}
          version={profile.photo_version}
          alt={profile.photo_version ? `Photo of ${profile.name}` : "No photo yet"}
          className={styles.bodyPhoto}
        />
        <PhotoPicker
          chooseLabel={uploading ? "Uploading…" : profile.photo_version ? "Replace photo" : "Choose a photo"}
          disabled={uploading}
          onFile={photo}
          onReject={setError}
        />
      </section>

      <DetailsForm profile={profile} onSaved={setProfile} />
      <Wardrobe profileId={id} options={options} items={items} onChange={setItems} />

      <p>
        <button type="button" className="text-button" onClick={remove}>
          Delete this profile
        </button>
      </p>
    </>
  );
}
