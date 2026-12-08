
FROM debian:bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
        openssh-server \
        openssh-client \
        python3 \
        iputils-ping \
        iproute2 \
        net-tools \
        procps \
        sudo \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /var/run/sshd

RUN useradd -m -s /bin/bash student \
    && echo "student ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/student \
    && mkdir -p /home/student/.ssh \
    && chmod 700 /home/student/.ssh

RUN ssh-keygen -t ed25519 -N "" -f /home/student/.ssh/id_ed25519 -C "scx61-week01-cluster" \
    && cat /home/student/.ssh/id_ed25519.pub >> /home/student/.ssh/authorized_keys \
    && chmod 600 /home/student/.ssh/authorized_keys /home/student/.ssh/id_ed25519 \
    && chmod 644 /home/student/.ssh/id_ed25519.pub \
    && chown -R student:student /home/student/.ssh

RUN printf 'Host node0 node1 node2 node3 node4\n\tStrictHostKeyChecking no\n\tUserKnownHostsFile /dev/null\n\tLogLevel ERROR\n' \
    > /home/student/.ssh/config \
    && chmod 600 /home/student/.ssh/config \
    && chown student:student /home/student/.ssh/config

RUN mkdir -p /root/.ssh \
    && cp /home/student/.ssh/id_ed25519 /home/student/.ssh/id_ed25519.pub /root/.ssh/ \
    && cp /home/student/.ssh/id_ed25519.pub /root/.ssh/authorized_keys \
    && cp /home/student/.ssh/config /root/.ssh/config \
    && chmod 700 /root/.ssh \
    && chmod 600 /root/.ssh/id_ed25519 /root/.ssh/config /root/.ssh/authorized_keys \
    && chmod 644 /root/.ssh/id_ed25519.pub

RUN ssh-keygen -A

EXPOSE 22

RUN apt-get update && apt-get install -y --no-install-recommends \
        openmpi-bin \
        python3-numpy \
        python3-pil \
        python3-mpi4py \
    && rm -rf /var/lib/apt/lists/*

RUN mkdir -p /home/student/work && chown student:student /home/student/work

COPY entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod 755 /usr/local/bin/entrypoint.sh

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
CMD ["/usr/sbin/sshd", "-D", "-e"]

RUN apt-get update && apt-get install -y --no-install-recommends python3-pip \
    && rm -rf /var/lib/apt/lists/* \
    && python3 -m pip install --no-cache-dir --break-system-packages "ray==2.60.0"
