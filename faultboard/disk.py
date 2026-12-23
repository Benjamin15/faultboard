"""Un disque qui peut perdre le courant.

`kill -9` ne suffit pas à tester la durabilité : le programme meurt, mais le système finit
d'écrire à sa place. Ici, le dossier de données est un vrai système de fichiers ext4, posé sur
une image disque. Pour simuler une coupure, on fige le service et on copie l'image telle quelle :
elle contient ce qui a atteint le disque, sans ce que le système gardait encore en mémoire.
Le service redémarre sur la copie, et ext4 rejoue son journal comme après une vraie panne.
"""

from __future__ import annotations

from .docker import docker

TOOLS_IMAGE = "debian:12-slim"  # contient déjà mkfs.ext4 et losetup
SIZE = "4G"  # image creuse : seule la place utilisée est vraiment prise
# Par défaut, ext4 valide son journal toutes les 5 s. On l'en empêche pour que la copie ne soit
# jamais prise au milieu d'une écriture, et que rien ne soit sauvé par hasard.
MOUNT_OPTIONS = "commit=300,noatime"


class Disk:
    def __init__(self, run: str) -> None:
        self.helper = f"{run}-disk"
        self.images = f"{run}-images"
        self.run = run
        self.devices: list[str] = []  # un par vie du disque ; le dernier est le bon

    @property
    def volume(self) -> str:
        """Volume Docker à monter dans le service."""
        return f"{self.run}-data{len(self.devices)}"

    async def create(self) -> None:
        if not await docker("image", "ls", "-q", TOOLS_IMAGE):
            await docker("pull", "-q", TOOLS_IMAGE)
        await docker("volume", "create", self.images)
        # Les périphériques loop appartiennent à la machine : il faut un conteneur privilégié.
        # Il ne lance que des outils de Debian, jamais le code d'un auteur.
        await docker(
            "run", "-d", "--privileged", "--network", "none", "--name", self.helper,
            "-v", "/dev:/dev", "-v", f"{self.images}:/images", TOOLS_IMAGE, "sleep", "infinity",
        )  # fmt: skip
        # Le dossier lost+found empêcherait certaines technos d'y voir un dossier vide.
        await self._sh(
            f"truncate -s {SIZE} /images/1 && mkfs.ext4 -q /images/1"
            " && mount -o loop /images/1 /mnt && rmdir /mnt/lost+found && umount /mnt"
        )
        await self._plug("/images/1")

    async def settle(self) -> None:
        """Écrit tout pour de bon, une fois l'installation finie et avant que la charge commence.

        Dans la vraie vie, l'installation date de bien avant la panne. Sans ça, on reprocherait
        à une techno un fichier de configuration créé deux secondes plus tôt par son image.
        """
        await self._sh(f"mount {self.devices[-1]} /mnt && sync -f /mnt && umount /mnt")

    async def copy(self) -> None:
        """Garde le disque dans l'état exact où il se trouve. Le service doit être figé."""
        life = len(self.devices)
        await self._sh(f"cp --sparse=always /images/{life} /images/{life + 1}")

    async def swap(self) -> None:
        """Remplace le disque par sa dernière copie. L'ancien service doit être supprimé."""
        await self._plug(f"/images/{len(self.devices) + 1}")

    async def _plug(self, image: str) -> None:
        self.devices.append(await self._sh(f"losetup --find --show {image}"))
        await docker(
            "volume", "create", "--driver", "local", "--opt", "type=ext4",
            "--opt", f"device={self.devices[-1]}", "--opt", f"o={MOUNT_OPTIONS}", self.volume,
        )  # fmt: skip

    async def _sh(self, script: str) -> str:
        return await docker("exec", self.helper, "sh", "-c", script)

    async def close(self) -> None:
        """À appeler une fois le service supprimé."""
        for device in self.devices:
            await docker("exec", self.helper, "losetup", "-d", device, check=False)
        await docker("rm", "-f", self.helper, check=False)
        volumes = [f"{self.run}-data{life + 1}" for life in range(len(self.devices))]
        await docker("volume", "rm", "-f", *volumes, self.images, check=False)
